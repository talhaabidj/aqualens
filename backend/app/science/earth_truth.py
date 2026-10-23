"""Earth Truth: run the production science on every reference scene.

For each golden SceneCut this module calls the *production* conversion
(:func:`app.services.satellite.planetary_provider.bandstack_from_cut`), the
production indices and the production risk model, then checks:

1. **Physics invariants** (:mod:`app.science.invariants`) — must hold.
2. **Regression** against ``truth/expectations.json`` — every index, the
   water fraction and the 0–100 score must stay within tolerance of the
   approved values. Moving an expectation is a governed science change.

Invariant failures that are already known and tracked live in
``truth/known_violations.json`` (governed, human-owned). The check ratchets on
that list: a known violation is reported as a warning, any new violation or any
regression fails, and a known violation that now passes is reported so a human
can shrink the list. The list can only get shorter without a human decision.

Usage (from ``backend/``)::

    python -m app.science.earth_truth check     # exit 0 clean, 3 only known violations, 1 failure
    python -m app.science.earth_truth baseline  # rewrite expectations (governed)
    python -m app.science.earth_truth known     # record current failures as known (governed)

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
KNOWN_VIOLATIONS_FILE = TRUTH_DIR / "known_violations.json"
# 1: physics broken (a new invariant violation). 4: physics holds but approved values moved, so a
# governed re-baseline is due (normal on a science merge request, a failure on main).
EXIT_PASS, EXIT_FAIL, EXIT_KNOWN_ONLY, EXIT_MOVED = 0, 1, 3, 4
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
    confidence: str = "unknown"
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
            "confidence": self.confidence,
        }


def _r(x: float, nd: int = 4) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), nd)


def evaluate_site(site: Site, cut: SceneCut) -> SiteResult:
    """Run the production science on one reference scene."""
    from app.science.quality import CLOUDY, SCL
    from app.services.confidence import assess
    from app.services.indices import compute_all, water_mask
    from app.services.risk_model import score_risk
    from app.services.satellite.planetary_provider import align_to_grid, bandstack_from_cut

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
    quality = assess(stack, bundle)
    result.confidence = quality.level
    checks = [inv.reflectance_bounds(bands, stack.valid_mask)]
    if "glint" in site.roles:
        checks.append(inv.glint_lowers_confidence(quality.swir_water_p50, quality.level))
    if "SCL" in cut.dn and site.kind == "water":
        scl_aligned = align_to_grid(cut.dn["SCL"], cut.grids["SCL"], cut.target_grid, 0)
        checks.append(inv.scl_water_kept((scl_aligned == int(SCL.WATER)) & stack.valid_mask, water))
    if "SCL" in cut.dn:
        # Same alignment function as production, so a shifted cloud edge cannot hide here.
        scl = align_to_grid(cut.dn["SCL"], cut.grids["SCL"], cut.target_grid, 0)
        cloudy = np.isin(scl, [int(c) for c in CLOUDY])
        checks.append(inv.cloud_not_scored(cloudy, stack.valid_mask))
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
    if "confidence" in expected and got["confidence"] != expected["confidence"]:
        out.append(f"confidence: {expected['confidence']} → {got['confidence']}")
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
    data: dict[str, Any] = json.loads(path.read_text())
    return data


def load_known_violations(path: Path = KNOWN_VIOLATIONS_FILE) -> dict[str, dict[str, str]]:
    """``{"<site>/<invariant>": {"reason": ..., "tracking": ...}}``; empty when absent."""
    if not path.exists():
        return {}
    violations: dict[str, dict[str, str]] = json.loads(path.read_text()).get("violations", {})
    return violations


def violation_key(scope: str, invariant: str) -> str:
    return f"{scope}/{invariant}"


@dataclass(frozen=True, slots=True)
class Ratchet:
    """Failing invariants split against the known-violations list."""

    new: tuple[str, ...]
    known: tuple[str, ...]
    resolved: tuple[str, ...]

    @classmethod
    def classify(cls, failing: set[str], known: set[str]) -> Ratchet:
        return cls(
            new=tuple(sorted(failing - known)),
            known=tuple(sorted(failing & known)),
            resolved=tuple(sorted(known - failing)),
        )


def exit_code(ratchet: Ratchet, regressions: int) -> int:
    """1 on a new violation; 4 when only approved values moved; 3 when only known entries remain."""
    if ratchet.new:
        return EXIT_FAIL
    if regressions:
        return EXIT_MOVED
    if ratchet.known or ratchet.resolved:
        return EXIT_KNOWN_ONLY
    return EXIT_PASS


def failing_keys(
    results: dict[str, SiteResult], pair_checks: list[inv.InvariantResult]
) -> set[str]:
    keys = {
        violation_key(sid, r.name)
        for sid, res in results.items()
        for r in res.invariants
        if not r.passed
    }
    keys |= {violation_key("cross_baseline", r.name) for r in pair_checks if not r.passed}
    return keys


def build_report(
    results: dict[str, SiteResult],
    pair_checks: list[inv.InvariantResult],
    known: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """The Earth Truth report as a dict (what ``report.json`` holds), without writing files."""
    known = known or {}
    failing = failing_keys(results, pair_checks)
    ratchet = Ratchet.classify(failing, set(known))
    regressions = sum(1 for r in results.values() if r.regressions)
    code = exit_code(ratchet, regressions)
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
            "invariant_failures": len(failing),
            "new_violations": list(ratchet.new),
            "known_violations": list(ratchet.known),
            "resolved_known_violations": list(ratchet.resolved),
            "sites_with_regressions": regressions,
            "status": {
                EXIT_PASS: "pass",
                EXIT_KNOWN_ONLY: "known",
                EXIT_MOVED: "moved",
                EXIT_FAIL: "fail",
            }[code],
            "exit_code": code,
            "passed": code == EXIT_PASS,
        },
    }
    return report


def write_reports(
    results: dict[str, SiteResult],
    pair_checks: list[inv.InvariantResult],
    out_dir: Path,
    known: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    known = known or {}
    report = build_report(results, pair_checks, known)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2, default=_json_default) + "\n")
    (out_dir / "junit.xml").write_text(_junit(results, pair_checks, known))
    (out_dir / "summary.md").write_text(_markdown(results, pair_checks, report["summary"], known))
    return report


def _json_default(o: Any) -> Any:
    if isinstance(o, float) and math.isnan(o):
        return None
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(type(o))


def _invariant_body(scope: str, r: inv.InvariantResult, known: dict[str, dict[str, str]]) -> str:
    if r.passed:
        return ""
    entry = known.get(violation_key(scope, r.name))
    if entry is not None:
        note = (
            f"known violation ({entry.get('tracking', 'truth/known_violations.json')}): {_fmt(r)}"
        )
        return f'<skipped message="{escape(note)}"/>'
    return f'<failure message="{escape(_fmt(r))}"/>'


def _junit(
    results: dict[str, SiteResult],
    pair_checks: list[inv.InvariantResult],
    known: dict[str, dict[str, str]],
) -> str:
    cases = []
    for sid, res in results.items():
        for r in res.invariants:
            body = _invariant_body(sid, r, known)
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
        body = _invariant_body("cross_baseline", r, known)
        cases.append(
            f'<testcase classname="earth_truth.invariants.cross_baseline" name="{r.name}">{body}</testcase>'
        )
    failures = sum("<failure" in c for c in cases)
    skipped = sum("<skipped" in c for c in cases)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<testsuite name="earth-truth" tests="{len(cases)}" failures="{failures}" skipped="{skipped}">\n  '
        + "\n  ".join(cases)
        + "\n</testsuite>\n"
    )


def _fmt(r: inv.InvariantResult) -> str:
    return f"{r.name}: {r.value:.4f} (limit {r.threshold:.4f}). {r.detail}"


def _markdown(
    results: dict[str, SiteResult],
    pair_checks: list[inv.InvariantResult],
    summary: dict[str, Any],
    known: dict[str, dict[str, str]],
) -> str:
    verdict = {
        "pass": "✅ all invariants hold, no regressions",
        "known": "🟠 only known, tracked violations remain",
        "moved": "🟡 physics holds; approved values moved: a governed re-baseline is due",
        "fail": "❌ new violation or regression",
    }[summary["status"]]
    lines = [
        "### Earth Truth",
        "",
        f"**{verdict}**",
        "",
        f"{summary['sites']} reference scenes · invariant failures: **{summary['invariant_failures']}** "
        f"(new **{len(summary['new_violations'])}**, known **{len(summary['known_violations'])}**) · "
        f"sites with regressions: **{summary['sites_with_regressions']}**",
        "",
        "| Site | Baseline | Score | Level | Water | Dark-water NIR p10 | Invariants | Regression |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for sid, res in results.items():
        bad = [
            ("🟠 " if violation_key(sid, r.name) in known else "❌ ") + r.name
            for r in res.invariants
            if not r.passed
        ]
        inv_cell = "✅" if not bad else ", ".join(bad)
        reg_cell = "✅" if not res.regressions else "⚠️ " + "; ".join(res.regressions)
        nir = "—" if math.isnan(res.water_p10_nir) else f"{res.water_p10_nir:.3f}"
        lines.append(
            f"| {sid} | {res.baseline} | {res.score:.1f} | {res.level} | {res.water_fraction:.2f} | {nir} | "
            f"{inv_cell} | {reg_cell} |"
        )
    for r in pair_checks:
        mark = (
            "✅"
            if r.passed
            else ("🟠" if violation_key("cross_baseline", r.name) in known else "❌")
        )
        lines.append("")
        lines.append(f"Cross-baseline check `{r.name}`: {mark} {_fmt(r)}")
    if summary["resolved_known_violations"]:
        lines += [
            "",
            "**Now passing — remove from `truth/known_violations.json` (governed, human sign-off):** "
            + ", ".join(f"`{k}`" for k in summary["resolved_known_violations"]),
        ]
    lines += ["", "🟠 known and tracked in `truth/known_violations.json` · ❌ new", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.science.earth_truth")
    parser.add_argument("command", choices=["check", "baseline", "known"])
    parser.add_argument("--report-dir", type=Path, default=Path("reports/earth-truth"))
    args = parser.parse_args(argv)

    results, pair_checks = run()
    # The files are read when the command runs (not bound as defaults at import), so the command
    # reads and writes the same files.
    expectations = load_expectations(EXPECTATIONS_FILE)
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
    if args.command == "known":
        current = load_known_violations(KNOWN_VIOLATIONS_FILE)
        failing = failing_keys(results, pair_checks)
        violations = {
            key: current.get(key, {"reason": "", "tracking": ""}) for key in sorted(failing)
        }
        KNOWN_VIOLATIONS_FILE.write_text(
            json.dumps({"violations": violations}, indent=2, ensure_ascii=False) + "\n"
        )
        print(f"wrote {KNOWN_VIOLATIONS_FILE} with {len(violations)} known violations")
        return 0
    for sid, res in results.items():
        res.regressions = compare(res, expectations["sites"].get(sid), tol)
    known = load_known_violations(KNOWN_VIOLATIONS_FILE)
    report = write_reports(results, pair_checks, args.report_dir, known)
    print((args.report_dir / "summary.md").read_text())
    return int(report["summary"]["exit_code"])


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
