"""Then versus now: the May 2026 science run against today's checks.

AquaLens's original science (GitHub, MIT, frozen at ``4f20005``, May 2026) is still in this
repository's history. This module runs it, unmodified, on the frozen scenes today's checks use and
reports what today's checks make of it: the Earth Truth physics invariants on the reference scenes
and the NOAA lab match-ups. It is the measured answer to "how wrong was it?", not a story.

What runs verbatim from the May tree: ``app/services/indices.py`` (indices, water test,
aggregation), ``app/services/risk_model.py`` (score and level), ``app/services/satellite/base.py``
(``BandStack``) and the May provider's ``_resize_nearest`` resampler. The May provider read bands
from the COGs over the network, so its conversion is re-expressed here on the stored DN windows,
line for line: ``DN / 10 000`` with no offset, pixels outside the polygon or equal to the no-data
value masked, 20 m bands resampled to the 10 m shape by the May resampler, no cloud mask (the May
code had none). The enums the May modules import (``IndexName``, ``RiskLevel``, ``Urgency``,
``WaterColor``, ``Odor``) are extracted verbatim from the May model files so that the May database
tables are never imported; ``FieldEvidence`` is a stub because the May score is called without
field evidence, as the May pipeline called it for a satellite-only assessment.

The May code runs in a child process started with ``-I`` whose ``sys.path`` holds the May package
and not today's; today's checks run in this process on the arrays the child writes. A check that
needs today's confidence model (glint) has no May counterpart and is not counted. This is a
report, not a gate: the May code is history and nothing here can be fixed. Exit 0 when the report
is written, 1 when the May code could not be run.

Usage (from ``backend/``)::

    python -m app.science.then_vs_now --report-dir ../reports/then-vs-now [--ref <commit>]
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import logging
import math
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from app.science import invariants as inv
from app.science.golden import GOLDEN_DIR, Site, load_sites
from app.science.outside_check import extract
from app.science.scene import SceneCut

LOGGER = logging.getLogger(__name__)

MAY_REF = "4f20005f2655f1ce3d0a5a9acd8ca2e3d673dcd2"
REPO_DIR = Path(__file__).resolve().parents[3]
BACKEND_PREFIX = "backend/"
# Run exactly as committed in May.
VERBATIM = (
    "app/services/indices.py",
    "app/services/risk_model.py",
    "app/services/satellite/base.py",
)
# Only these classes are taken from the May model files (the rest are database tables).
ENUMS = {
    "app/models/spectral_index.py": ["IndexName"],
    "app/models/risk_assessment.py": ["RiskLevel", "Urgency"],
    "app/models/evidence.py": ["WaterColor", "Odor"],
}
RESAMPLER_FILE = "app/services/satellite/planetary_provider.py"
RESAMPLER = "_resize_nearest"
PACKAGES = ("app", "app/models", "app/services", "app/services/satellite")
FIELD_EVIDENCE_STUB = (
    "class FieldEvidence:\n"
    '    """Stub: the May score is run without field evidence, as for a satellite-only assessment."""\n'
)
SUBPROCESS_TIMEOUT = 1800
BAND_NAMES = ("blue", "green", "red", "red_edge", "nir", "swir")

Show = Callable[[str], str]


# ------------------------------------------------------------------ the May code, materialised


def git_show(ref: str = MAY_REF, repo: Path = REPO_DIR) -> Show:
    """A reader of ``backend/<path>`` at ``ref`` from this repository's history."""

    def show(path: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(repo), "show", f"{ref}:{BACKEND_PREFIX}{path}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            raise RuntimeError(f"git show {ref[:7]}:{path}: {done.stderr.strip()[:200]}")
        return done.stdout

    return show


def extract_classes(source: str, names: list[str]) -> str:
    """The named top-level classes of ``source``, verbatim, in file order (ast, no import)."""
    tree = ast.parse(source)
    parts = [
        ast.get_source_segment(source, node) or ""
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name in names
    ]
    found = {n.name for n in tree.body if isinstance(n, ast.ClassDef) and n.name in names}
    if missing := sorted(set(names) - found):
        raise ValueError(f"classes not found: {missing}")
    return "\n\n\n".join(parts)


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()[:12]


def materialise(show: Show, dest: Path) -> dict[str, str]:
    """Write the May package under ``dest`` and return the hash of every piece written."""
    pieces: dict[str, str] = {}
    for rel in PACKAGES:
        (dest / rel).mkdir(parents=True, exist_ok=True)
        (dest / rel / "__init__.py").write_text("")
    for rel in VERBATIM:
        code = show(rel)
        (dest / rel).write_text(code)
        pieces[rel] = _hash(code)
    for rel, names in ENUMS.items():
        code = "from __future__ import annotations\n\nfrom enum import StrEnum\n\n\n"
        code += extract_classes(show(rel), names) + "\n"
        if rel.endswith("evidence.py"):
            code += "\n\n" + FIELD_EVIDENCE_STUB
        (dest / rel).write_text(code)
        pieces[f"{rel}:{','.join(names)}"] = _hash(code)
    resampler = extract(show(RESAMPLER_FILE), [RESAMPLER])
    (dest / "app/services/satellite/may_resample.py").write_text(
        "import numpy as np\n\n\n" + resampler + "\n"
    )
    pieces[f"{RESAMPLER_FILE}:{RESAMPLER}"] = _hash(resampler)
    return pieces


# The child process. ``sys.path`` starts with the May package, so ``app`` is the May tree; today's
# backend is not on the path (``-I`` drops the working directory and PYTHONPATH). The conversion
# block mirrors the May provider's ``_read_bands`` on stored DN windows.
RUNNER = r"""
import json, sys
job = json.load(sys.stdin)
sys.path.insert(0, job["package"])
import numpy as np
from affine import Affine
from rasterio.crs import CRS
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from app.services.indices import compute_all, water_mask
from app.services.risk_model import score_risk
from app.services.satellite.base import BandStack
from app.services.satellite.may_resample import _resize_nearest

BANDS = {"blue": "B02", "green": "B03", "red": "B04", "red_edge": "B05", "nir": "B08", "swir": "B11"}
REFLECTANCE_SCALE, NODATA = 10_000.0, 0
out = []
for base in job["cuts"]:
    with open(base + ".json") as f:
        side = json.load(f)
    with np.load(base + ".npz") as npz:
        dn = {k: npz[k] for k in npz.files}
    raw = {}
    for friendly, key in BANDS.items():
        g = side["grids"][key]
        transform, crs = Affine(*g["transform"]), CRS.from_wkt(g["crs"])
        geom = transform_geom("EPSG:4326", crs, side["geometry"])
        outside = geometry_mask([geom], out_shape=tuple(g["shape"]), transform=transform)
        data = np.asarray(dn[key], dtype=np.float32) / REFLECTANCE_SCALE
        raw[friendly] = (data, outside | (dn[key] == NODATA))
    target = max((d.shape for d, _ in raw.values()), key=lambda s: s[0] * s[1])
    aligned, masks = {}, {}
    for friendly, (data, mask) in raw.items():
        if data.shape != target:
            data, mask = _resize_nearest(data, target), _resize_nearest(mask, target)
        aligned[friendly] = np.where(mask, np.nan, data)
        masks[friendly] = mask
    valid = np.ones(target, dtype=bool)
    for friendly, mask in masks.items():
        valid = valid & (~mask) & np.isfinite(aligned[friendly])
    stack = BandStack(valid_mask=valid, **aligned)
    bundle = compute_all(stack)
    water = water_mask(stack)
    risk = score_risk(bundle.aggregates)
    name = base.rsplit("/", 1)[-1]
    np.savez_compressed(job["out_dir"] + "/" + name + ".npz", valid=valid, water=water, **aligned)
    out.append({
        "name": name,
        "item_id": side["item_id"],
        "baseline": side["properties"].get("s2:processing_baseline"),
        "indices": {a.name.value: float(a.value) for a in bundle.aggregates},
        "water_fraction": float(bundle.water_fraction),
        "score": float(risk.score) * 100.0,
        "level": risk.level.value,
    })
print(json.dumps(out))
"""


def run_may(package: Path, cuts: list[Path], out_dir: Path) -> list[dict[str, Any]]:
    """Run the May science on every cut (a ``<name>.npz`` + ``<name>.json`` base path), apart."""
    out_dir.mkdir(parents=True, exist_ok=True)
    job = {"package": str(package), "cuts": [str(c) for c in cuts], "out_dir": str(out_dir)}
    done = subprocess.run(
        [sys.executable, "-I", "-c", RUNNER],
        input=json.dumps(job),
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_TIMEOUT,
        check=False,
    )
    if done.returncode != 0:
        tail = (done.stderr or "").strip().splitlines()[-1:] or ["no output"]
        raise RuntimeError(f"the May code failed (exit {done.returncode}): {tail[0][:300]}")
    answer = json.loads(done.stdout.strip().splitlines()[-1])
    if not isinstance(answer, list):
        raise RuntimeError("the May code returned no list")
    return answer


def load_arrays(out_dir: Path, name: str) -> dict[str, np.ndarray]:
    with np.load(out_dir / f"{name}.npz") as npz:
        return {k: npz[k] for k in npz.files}


# ------------------------------------------------------------------ today's checks on May's arrays


def checks_on(
    site: Site, cut: SceneCut, arrays: dict[str, np.ndarray], water_fraction: float
) -> list[inv.InvariantResult]:
    """The checks :func:`app.science.earth_truth.evaluate_site` runs, on the May stack."""
    from app.science.quality import CLOUDY, SCL
    from app.services.satellite.planetary_provider import align_to_grid

    valid, water = arrays["valid"], arrays["water"]
    bands = {k: arrays[k] for k in BAND_NAMES}
    checks = [inv.reflectance_bounds(bands, valid)]
    scl = None
    if "SCL" in cut.dn:
        scl = align_to_grid(cut.dn["SCL"], cut.grids["SCL"], cut.target_grid, 0)
        if scl.shape != valid.shape:  # the May resampler picked another shape: no SCL checks
            scl = None
    if scl is not None and site.kind == "water":
        checks.append(inv.scl_water_kept((scl == int(SCL.WATER)) & valid, water))
    if scl is not None:
        cloudy = np.isin(scl, [int(c) for c in CLOUDY])
        checks.append(inv.cloud_not_scored(cloudy, valid))
    if site.kind == "water" and "invariants" in site.roles:
        checks += [
            inv.dark_water_nir(arrays["nir"], water),
            inv.dark_water_swir(arrays["swir"], water),
        ]
    if site.kind in {"land", "urban"}:
        checks.append(inv.land_control(water_fraction))
    return checks


def nir_p10(arrays: dict[str, np.ndarray]) -> float:
    water = arrays["water"]
    return float(np.nanpercentile(arrays["nir"][water], 10)) if water.sum() else float("nan")


def _r(x: float, nd: int = 4) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), nd)


def _failed(checks: list[inv.InvariantResult]) -> list[str]:
    return [c.name for c in checks if not c.passed]


def earth_truth_block(package: Path, work: Path) -> dict[str, Any]:
    """Then and now on the Earth Truth reference scenes, under today's invariants."""
    from app.science.earth_truth import cross_baseline
    from app.science.earth_truth import run as run_now

    now, now_cross = run_now()
    sites = {s.id: s for s in load_sites()}
    cuts = [GOLDEN_DIR / sid for sid in now]
    may = run_may(package, cuts, work / "golden")
    rows, p10 = [], {}
    then_total = then_failed = now_total = now_failed = 0
    for r in may:
        site, n = sites[r["name"]], now[r["name"]]
        cut = SceneCut.load(GOLDEN_DIR / site.id)
        arrays = load_arrays(work / "golden", r["name"])
        checks = checks_on(site, cut, arrays, r["water_fraction"])
        p10[site.id] = nir_p10(arrays)
        now_checks = [c for c in n.invariants if c.name != "glint_lowers_confidence"]
        then_total += len(checks)
        then_failed += len(_failed(checks))
        now_total += len(now_checks)
        now_failed += len(_failed(now_checks))
        rows.append(
            {
                "site": site.id,
                "name": site.name,
                "kind": site.kind,
                "baseline": r["baseline"],
                "then": {
                    "score": _r(r["score"], 1),
                    "level": r["level"],
                    "water_fraction": _r(r["water_fraction"]),
                    "water_nir_p10": _r(p10[site.id]),
                    "checks": [c.as_dict() for c in checks],
                    "failed": _failed(checks),
                },
                "now": {
                    "score": _r(n.score, 1),
                    "level": n.level,
                    "confidence": n.confidence,
                    "water_fraction": _r(n.water_fraction),
                    "water_nir_p10": _r(n.water_p10_nir),
                    "failed": _failed(now_checks),
                },
            }
        )
    then_cross = []
    if "erie_central_2021" in p10 and "erie_central_2025" in p10:
        then_cross = [inv.cross_baseline_nir(p10["erie_central_2021"], p10["erie_central_2025"])]
    then_total += len(then_cross)
    then_failed += len(_failed(then_cross))
    now_total += len(now_cross)
    now_failed += len(_failed(now_cross))
    # Sanity: the cross-baseline pairing is the same function on both sides.
    assert len(now_cross) == len(cross_baseline(now))
    return {
        "scenes": len(rows),
        "then": {
            "checks": then_total,
            "failed": then_failed,
            "cross_baseline": [c.as_dict() for c in then_cross],
        },
        "now": {
            "checks": now_total,
            "failed": now_failed,
            "cross_baseline": [c.as_dict() for c in now_cross],
        },
        "level_changed": sum(1 for row in rows if row["then"]["level"] != row["now"]["level"]),
        "rows": rows,
    }


def noaa_block(package: Path, work: Path) -> dict[str, Any]:
    """Then and now on the NOAA lab match-ups, summarised by the NOAA module's own functions."""
    from app.science import noaa

    now_rows = noaa.evaluate()
    if not now_rows:
        return {"n": 0}
    by_name = {m.name: m for m in now_rows}
    may = run_may(package, [noaa.CUTS_DIR / m.name for m in now_rows], work / "noaa")
    then_rows = [
        noaa.MatchUp(
            r["name"],
            r["item_id"],
            r["baseline"],
            noaa.baseline_era(r["baseline"]),
            by_name[r["name"]].chla,
            by_name[r["name"]].microcystin,
            float(r["indices"]["NDCI"]),
            r["score"],
            r["level"],
        )
        for r in may
    ]
    eras = sorted({m.era for m in now_rows})

    def block(rows: list[noaa.MatchUp]) -> dict[str, Any]:
        return {
            "overall": noaa.summarise_block(rows),
            "by_era": {
                era: noaa.summarise_block([m for m in rows if m.era == era]) for era in eras
            },
        }

    return {"n": len(then_rows), "then": block(then_rows), "now": block(now_rows)}


# ------------------------------------------------------------------ the report


def build_report(
    ref: str, pieces: dict[str, str], earth: dict[str, Any], lab: dict[str, Any]
) -> dict[str, Any]:
    return {"ref": ref, "pieces": pieces, "earth_truth": earth, "noaa": lab}


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.0f} %"


def _lab_rows(then: dict[str, Any], now: dict[str, Any]) -> list[tuple[str, str, str]]:
    def risk(b: dict[str, Any], key: str) -> Any:
        return b.get("risk_level", {}).get(key)

    def flagged(b: dict[str, Any]) -> str:
        return (
            f"{risk(b, 'of_those_flagged_medium_or_high')} of {risk(b, 'alert_level_1_or_above')}"
        )

    def alarms(b: dict[str, Any]) -> str:
        return f"{risk(b, 'of_those_flagged_medium_or_high_anyway')} of {risk(b, 'below_alert_level_1')}"

    def rho(b: dict[str, Any]) -> str:
        return (
            "undefined"
            if "spearman_rho" not in b
            else f"{b['spearman_rho']:.2f} ({b['ci95'][0]:.2f} to {b['ci95'][1]:.2f})"
        )

    return [
        (
            "Level in the lab's WHO band",
            _pct(risk(then, "who_band_agreement")),
            _pct(risk(now, "who_band_agreement")),
        ),
        ("Alert-level samples flagged medium or high", flagged(then), flagged(now)),
        ("Samples below alert level flagged anyway", alarms(then), alarms(now)),
        (
            "Precision / recall at alert level 1",
            f"{_pct(risk(then, 'alert_precision'))} / {_pct(risk(then, 'alert_recall'))}",
            f"{_pct(risk(now, 'alert_precision'))} / {_pct(risk(now, 'alert_recall'))}",
        ),
        ("Spearman rho, NDCI against lab chlorophyll-a (95 % interval)", rho(then), rho(now)),
        (
            "Above the EPA microcystin limit, flagged",
            f"{then.get('of_those_flagged_medium_or_high')} of {then.get('microcystin_at_or_above_epa')}",
            f"{now.get('of_those_flagged_medium_or_high')} of {now.get('microcystin_at_or_above_epa')}",
        ),
    ]


def markdown(report: dict[str, Any]) -> str:
    earth, lab = report["earth_truth"], report["noaa"]
    lines = [
        "# Then versus now: the May 2026 science under today's checks",
        "",
        f"The May code (`{report['ref'][:7]}`, run verbatim: indices, water test, score, level, resampler; "
        "the band conversion re-expressed on the stored DN windows with no offset and no cloud mask) "
        "on the same frozen scenes as today's science, judged by today's checks. A report, not a gate.",
        "",
        "## Earth Truth reference scenes",
        "",
        f"- Then: **{earth['then']['failed']} of {earth['then']['checks']}** physics checks fail on {earth['scenes']} scenes.",
        f"- Now: {earth['now']['failed']} of {earth['now']['checks']} fail{' (the known, tracked violations)' if earth['now']['failed'] else ''}.",
        f"- The public level differs on {earth['level_changed']} of {earth['scenes']} scenes. Today's confidence "
        "stands beside today's level: the product shows no level when it is insufficient (the land and urban "
        "controls). The May code had no confidence model.",
        "",
        "| Scene | Baseline | Then: score (level) | Then: failed checks | Now: score (level; confidence) | Now: failed checks |",
        "|---|---|---|---|---|---|",
    ]
    for row in earth["rows"]:
        t, n = row["then"], row["now"]
        lines.append(
            f"| {row['name']} | {row['baseline'] or '?'} | {t['score']} ({t['level']}) | "
            f"{', '.join(t['failed']) or 'none'} | {n['score']} ({n['level']}; {n.get('confidence', '?')}) | {', '.join(n['failed']) or 'none'} |"
        )
    for c in earth["then"]["cross_baseline"]:
        lines.append("")
        lines.append(
            f"Cross-baseline (the same calm site before and after the 2022 change), then: "
            f"{'passes' if c['passed'] else 'fails'} ({c['detail']}: {c['value']:.4f}, limit {c['threshold']})."
        )
    if lab.get("n"):
        lines += [
            "",
            f"## NOAA lab truth ({lab['n']} match-ups)",
            "",
            "| | Then (May code) | Now |",
            "|---|---|---|",
        ]
        for label, then, now in _lab_rows(lab["then"]["overall"], lab["now"]["overall"]):
            lines.append(f"| {label} | {then} | {now} |")
        for era in lab["then"]["by_era"]:
            t, n = lab["then"]["by_era"][era], lab["now"]["by_era"][era]
            lines += [
                "",
                f"### {era} ({t['n']} match-ups)",
                "",
                "| | Then | Now |",
                "|---|---|---|",
            ]
            for label, then, now in _lab_rows(t, n):
                lines.append(f"| {label} | {then} | {now} |")
    lines += ["", "## What ran", ""]
    lines += [f"- `{k}`: sha256 {v}" for k, v in report["pieces"].items()]
    return "\n".join(lines) + "\n"


def write_reports(report: dict[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    (report_dir / "summary.md").write_text(markdown(report))


def run(ref: str, show: Show, report_dir: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="then-vs-now-") as tmp:
        work = Path(tmp)
        package = work / "may"
        pieces = materialise(show, package)
        LOGGER.info("May code materialised: %s", pieces)
        earth = earth_truth_block(package, work)
        lab = noaa_block(package, work)
    report = build_report(ref, pieces, earth, lab)
    write_reports(report, report_dir)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--ref", default=MAY_REF, help="the May commit (default: 4f20005)")
    parser.add_argument("--report-dir", type=Path, default=Path("reports/then-vs-now"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        report = run(args.ref, git_show(args.ref), args.report_dir)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"then-vs-now: {exc}", file=sys.stderr)
        return 1
    print(markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
