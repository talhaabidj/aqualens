"""Earth Truth: run the production science on every reference scene.

For each golden SceneCut this module calls the *production* conversion
(:func:`app.services.satellite.planetary_provider.bandstack_from_cut`), the
production indices and the production risk model, then checks:

1. **Physics invariants** (:mod:`app.science.invariants`) — must hold.
2. **Regression** against ``truth/expectations.json`` — every index, the
   water fraction and the 0–100 score must stay within tolerance of the
   approved values. Moving an expectation is a governed science change.

Usage (from ``backend/``)::

    python -m app.science.earth_truth check     # exit 1 on any failure
    python -m app.science.earth_truth baseline  # rewrite expectations (governed)

Outputs (``--report-dir``, default ``reports/earth-truth``): ``report.json``,
``junit.xml`` (GitLab test report) and ``summary.md`` (MR notes, flows).
Runtime is a few milliseconds per scene; no network.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np

from app.science import invariants as inv
from app.science.golden import GOLDEN_DIR, TRUTH_DIR, Site, load_sites
from app.science.scene import SceneCut

EXPECTATIONS_FILE = TRUTH_DIR / "expectations.json"
DEFAULT_TOLERANCE = {"index_abs": 0.01, "water_fraction_abs": 0.02, "score_abs": 1.0}


@dataclass(slots=True)
class SiteResult:
    site: Site
    item_id: str
    baseline: str | None
    seconds: float
    indices: dict[str, float]
    water_fraction: float
    score: float
    level: str
    water_p10_nir: float
    invariants: list[inv.InvariantResult] = field(default_factory=list)
    regressions: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.invariants) and not self.regressions

    def outputs(self) -> dict[str, Any]:
        return {
            "indices": {k: _r(v) for k, v in self.indices.items()},
            "water_fraction": _r(self.water_fraction),
            "score": _r(self.score, 2),
            "level": self.level,
        }


def _r(x: float, nd: int = 4) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), nd)


def evaluate_site(site: Site, cut: SceneCut) -> SiteResult:
    """Run the production science on one reference scene."""
    from app.services.indices import compute_all, water_mask
    from app.services.risk_model import score_risk
    from app.services.satellite.planetary_provider import bandstack_from_cut

    t0 = time.perf_counter()
    stack = bandstack_from_cut(cut)
    bundle = compute_all(stack)
    risk = score_risk(bundle.aggregates)
    water = water_mask(stack)
    seconds = time.perf_counter() - t0

    indices = {a.name.value: a.value for a in bundle.aggregates}
    bands = {k: getattr(stack, k) for k in ("blue", "green", "red", "red_edge", "nir", "swir")}
    nir_p10 = float(np.nanpercentile(stack.nir[water], 10)) if water.sum() else float("nan")
    result = SiteResult(
        site=site,
        item_id=cut.item_id,
        baseline=cut.properties.get("s2:processing_baseline"),
        seconds=seconds,
        indices=indices,
        water_fraction=bundle.water_fraction,
        score=risk.score * 100.0,
        level=risk.level.value,
        water_p10_nir=nir_p10,
    )
    checks = [inv.reflectance_bounds(bands, stack.valid_mask)]
    if site.kind == "water" and "invariants" in site.roles:
        checks += [inv.dark_water_nir(stack.nir, water), inv.dark_water_swir(stack.swir, water)]
    if site.kind in {"land", "urban"}:
        checks.append(inv.land_control(bundle.water_fraction))
    result.invariants = checks
    return result


def compare(
    result: SiteResult, expected: dict[str, Any] | None, tol: dict[str, float]
) -> list[str]:
    """Human-readable regression messages; empty when within tolerance."""
    if expected is None:
        return ["no approved expectation for this site"]
    out = []
    got = result.outputs()
    for name, value in got["indices"].items():
        want = expected["indices"].get(name)
        if not _close(value, want, tol["index_abs"]):
            out.append(f"{name}: {want} → {value}")
    if not _close(got["water_fraction"], expected["water_fraction"], tol["water_fraction_abs"]):
        out.append(f"water_fraction: {expected['water_fraction']} → {got['water_fraction']}")
    if not _close(got["score"], expected["score"], tol["score_abs"]):
        out.append(f"score: {expected['score']} → {got['score']}")
    if got["level"] != expected["level"]:
        out.append(f"level: {expected['level']} → {got['level']}")
    return out


def _close(a: float | None, b: float | None, tol: float) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= tol + 1e-12


def cross_baseline(results: dict[str, SiteResult]) -> list[inv.InvariantResult]:
    """Pair sites that share a location across the 2022 baseline change."""
    pairs = [("erie_central_2021", "erie_central_2025")]
    checks = []
    for before, after in pairs:
        if before in results and after in results:
            checks.append(
                inv.cross_baseline_nir(results[before].water_p10_nir, results[after].water_p10_nir)
            )
    return checks


def run(golden_dir: Path = GOLDEN_DIR) -> tuple[dict[str, SiteResult], list[inv.InvariantResult]]:
    results = {}
    for site in load_sites():
        base = golden_dir / site.id
        if not base.with_suffix(".npz").exists():
            continue
        results[site.id] = evaluate_site(site, SceneCut.load(base))
    return results, cross_baseline(results)


def load_expectations(path: Path = EXPECTATIONS_FILE) -> dict[str, Any]:
    if not path.exists():
        return {"tolerance": DEFAULT_TOLERANCE, "sites": {}}
    return json.loads(path.read_text())


def write_reports(
    results: dict[str, SiteResult], pair_checks: list[inv.InvariantResult], out_dir: Path
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    failing_inv = [(sid, r) for sid, res in results.items() for r in res.invariants if not r.passed]
    failing_inv += [("cross_baseline", r) for r in pair_checks if not r.passed]
    report = {
        "sites": {
            sid: {
                "name": res.site.name,
                "kind": res.site.kind,
                "item_id": res.item_id,
                "processing_baseline": res.baseline,
                "milliseconds": round(res.seconds * 1000, 2),
                "outputs": res.outputs(),
                "water_p10_nir": _r(res.water_p10_nir),
                "invariants": [r.as_dict() for r in res.invariants],
                "regressions": res.regressions,
            }
            for sid, res in results.items()
        },
        "cross_baseline": [r.as_dict() for r in pair_checks],
        "summary": {
            "sites": len(results),
            "invariant_failures": len(failing_inv),
            "sites_with_regressions": sum(1 for r in results.values() if r.regressions),
            "passed": not failing_inv and not any(r.regressions for r in results.values()),
        },
    }
    (out_dir / "report.json").write_text(json.dumps(report, indent=2, default=_json_default) + "\n")
    (out_dir / "junit.xml").write_text(_junit(results, pair_checks))
    (out_dir / "summary.md").write_text(_markdown(results, pair_checks, report["summary"]))
    return report


def _json_default(o: Any) -> Any:
    if isinstance(o, float) and math.isnan(o):
        return None
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(type(o))


def _junit(results: dict[str, SiteResult], pair_checks: list[inv.InvariantResult]) -> str:
    cases = []
    for sid, res in results.items():
        for r in res.invariants:
            body = "" if r.passed else f'<failure message="{escape(_fmt(r))}"/>'
            cases.append(
                f'<testcase classname="earth_truth.invariants.{sid}" name="{r.name}">{body}</testcase>'
            )
        body = (
            ""
            if not res.regressions
            else f'<failure message="{escape("; ".join(res.regressions))}"/>'
        )
        cases.append(f'<testcase classname="earth_truth.regression" name="{sid}">{body}</testcase>')
    for r in pair_checks:
        body = "" if r.passed else f'<failure message="{escape(_fmt(r))}"/>'
        cases.append(
            f'<testcase classname="earth_truth.invariants.cross_baseline" name="{r.name}">{body}</testcase>'
        )
    failures = sum("<failure" in c for c in cases)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<testsuite name="earth-truth" tests="{len(cases)}" failures="{failures}">\n  '
        + "\n  ".join(cases)
        + "\n</testsuite>\n"
    )


def _fmt(r: inv.InvariantResult) -> str:
    return f"{r.name}: {r.value:.4f} (limit {r.threshold:.4f}). {r.detail}"


def _markdown(
    results: dict[str, SiteResult], pair_checks: list[inv.InvariantResult], summary: dict[str, Any]
) -> str:
    lines = [
        "### Earth Truth",
        "",
        f"{summary['sites']} reference scenes · invariant failures: **{summary['invariant_failures']}** · "
        f"sites with regressions: **{summary['sites_with_regressions']}**",
        "",
        "| Site | Baseline | Score | Level | Water | Dark-water NIR p10 | Invariants | Regression |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for sid, res in results.items():
        bad = [r.name for r in res.invariants if not r.passed]
        inv_cell = "✅" if not bad else "❌ " + ", ".join(bad)
        reg_cell = "✅" if not res.regressions else "⚠️ " + "; ".join(res.regressions)
        nir = "—" if math.isnan(res.water_p10_nir) else f"{res.water_p10_nir:.3f}"
        lines.append(
            f"| {sid} | {res.baseline} | {res.score:.1f} | {res.level} | {res.water_fraction:.2f} | {nir} | "
            f"{inv_cell} | {reg_cell} |"
        )
    for r in pair_checks:
        lines.append("")
        lines.append(f"Cross-baseline check `{r.name}`: {'✅' if r.passed else '❌'} {_fmt(r)}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.science.earth_truth")
    parser.add_argument("command", choices=["check", "baseline"])
    parser.add_argument("--report-dir", type=Path, default=Path("reports/earth-truth"))
    args = parser.parse_args(argv)

    results, pair_checks = run()
    expectations = load_expectations()
    tol = {**DEFAULT_TOLERANCE, **expectations.get("tolerance", {})}
    if args.command == "baseline":
        expectations = {
            "tolerance": tol,
            "sites": {
                sid: {"item_id": res.item_id, **res.outputs()} for sid, res in results.items()
            },
        }
        EXPECTATIONS_FILE.write_text(json.dumps(expectations, indent=2, sort_keys=True) + "\n")
        print(f"wrote {EXPECTATIONS_FILE} for {len(results)} sites")
        return 0
    for sid, res in results.items():
        res.regressions = compare(res, expectations["sites"].get(sid), tol)
    report = write_reports(results, pair_checks, args.report_dir)
    print((args.report_dir / "summary.md").read_text())
    return 0 if report["summary"]["passed"] else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
