"""Outside Check: AquaLens's science checks, pointed at other people's code.

The same defect that broke AquaLens in May 2026 (Sentinel-2 L2A values read without ESA's
BOA_ADD_OFFSET from processing baseline 04.00) is in other open-source projects that read the same
files from the same provider. This check takes a registered public project, fetches the function
that converts pixels at a pinned commit, runs it unmodified on real scenes (one before the offset,
one current), and compares its answer with the production rule AquaLens uses
(:func:`app.services.satellite.planetary_provider.boa_add_offset_dn`). It also asks whether the
same function is still on the project's default branch.

It files one evidence issue per project (label ``outside-check``) with the numbers and a facts-only
draft report for the upstream project, and asks Upstream Analyst (advisory) to check every
statement of the draft against the evidence. Nothing leaves GitLab: a person decides whether to
report it upstream and records the decision under ``outside`` in
``backend/truth/watch_decisions.json`` by merge request; the next run then lists it as known.

The registry (``backend/truth/outside/registry.toml``) names each project, the file and commit,
the functions to extract and the points to sample. Only the read-only sampling runs; the project's
other code is never imported.

Cost: one STAC lookup and a few single-pixel range requests per point and scene, under a minute.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import logging
import math
import os
import tomllib
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.science.golden import TRUTH_DIR
from app.science.invariants import DARK_NIR_P10_MAX
from app.science.upstream_watch import DECISIONS_FILE, _api_json, _paged, start_analyst
from app.services.satellite.planetary_provider import boa_add_offset_dn

LOGGER = logging.getLogger(__name__)

REGISTRY_FILE = TRUTH_DIR / "outside" / "registry.toml"
ISSUE_LABEL = "outside-check"
RAW_URL = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"
STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
# Clear deep water reflects almost nothing in near-infrared: the Earth Truth dark-water limit.
DARK_WATER_NIR_MAX = DARK_NIR_P10_MAX
# A difference between their reflectance and the ESA value larger than this is the offset
# (0.1 in reflectance), not rounding.
DIFFERENCE_MIN = 0.05


@dataclass(slots=True)
class Target:
    """One registered project and the function to run."""

    name: str
    repo: str
    path: str
    ref: str
    default_branch: str
    functions: list[str]
    entry: str
    bands: list[str]
    points: list[dict[str, Any]]
    old_item: str
    mgrs_tile: str
    lon: float
    lat: float
    collection: str = "sentinel-2-l2a"
    fixed_names: list[str] = field(default_factory=list)


def load_registry(path: Path = REGISTRY_FILE) -> list[Target]:
    doc = tomllib.loads(path.read_text())
    return [Target(**entry) for entry in doc.get("targets", [])]


def fetch_source(repo: str, path: str, ref: str) -> str:  # pragma: no cover - network
    url = RAW_URL.format(repo=repo, ref=ref, path=path)
    with urllib.request.urlopen(url, timeout=30) as resp:
        return str(resp.read().decode())


def extract(source: str, names: list[str]) -> str:
    """The named top-level functions of ``source``, verbatim, in file order (ast, no import)."""
    tree = ast.parse(source)
    parts = [
        ast.get_source_segment(source, node) or ""
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    found = {n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names}
    if missing := sorted(set(names) - found):
        raise ValueError(f"functions not found: {missing}")
    return "\n\n\n".join(parts)


def function_hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()[:12]


def load_functions(code: str, filename: str) -> dict[str, Any]:
    """Run only the extracted functions' definitions, with the names they expect at module level."""
    from typing import Optional

    namespace: dict[str, Any] = {
        "math": math,
        "logger": logging.getLogger("outside_check.target"),
        "Any": Any,
        "Dict": dict,
        "List": list,
        "Optional": Optional,
    }
    exec(compile(code, filename, "exec"), namespace)
    return namespace


def esa_reflectance(raw: float, properties: dict[str, Any]) -> float:
    """The production rule: ``max(DN + offset, 0) / 10000`` with the offset from the baseline."""
    return max(raw + boa_add_offset_dn(properties), 0.0) / 10000.0


def _index(a: float, b: float) -> float | None:
    return None if a + b == 0 else (a - b) / (a + b)


def compare_point(
    sampled: dict[str, Any], properties: dict[str, Any], bands: list[str]
) -> dict[str, Any]:
    """Their reflectance per band against the ESA value from the same raw DN, plus the indices."""
    rows: dict[str, dict[str, float | None]] = {}
    theirs: dict[str, float] = {}
    ours: dict[str, float] = {}
    for band in bands:
        value = (sampled.get("values") or {}).get(band)
        if not value or value.get("raw") is None:
            rows[band] = {"raw": None, "theirs": None, "ours": None, "difference": None}
            continue
        raw = float(value["raw"])
        theirs[band] = float(value["reflectance"])
        ours[band] = esa_reflectance(raw, properties)
        rows[band] = {
            "raw": raw,
            "theirs": round(theirs[band], 4),
            "ours": round(ours[band], 4),
            "difference": round(theirs[band] - ours[band], 4),
        }
    out: dict[str, Any] = {"bands": rows}
    if {"B04", "B08"} <= theirs.keys():
        out["ndvi_theirs"] = _index(theirs["B08"], theirs["B04"])
        out["ndvi_ours"] = _index(ours["B08"], ours["B04"])
    if {"B03", "B08"} <= theirs.keys():
        out["ndwi_theirs"] = _index(theirs["B03"], theirs["B08"])
        out["ndwi_ours"] = _index(ours["B03"], ours["B08"])
    if "B08" in theirs:
        out["nir_theirs"] = theirs["B08"]
        out["nir_ours"] = ours["B08"]
    return out


def verdict(scene: dict[str, Any]) -> bool:
    """True when their value differs from the ESA value by the offset on any band of any point."""
    for point in scene["points"].values():
        for row in point["bands"].values():
            if row["difference"] is not None and abs(row["difference"]) >= DIFFERENCE_MIN:
                return True
    return False


def build_report(
    target: Target,
    code_hash: str,
    head_hash: str | None,
    scenes: list[dict[str, Any]],
) -> dict[str, Any]:
    present = [s["item"] for s in scenes if verdict(s)]
    return {
        "target": target.name,
        "repo": target.repo,
        "path": target.path,
        "ref": target.ref,
        "functions": target.functions,
        "function_hash": code_hash,
        "head_hash": head_hash,
        "still_at_head": None if head_hash is None else head_hash == code_hash,
        "scenes": scenes,
        "defect_on": present,
        "defect": bool(present),
        "fingerprint": fingerprint(target, code_hash),
    }


def fingerprint(target: Target, code_hash: str) -> str:
    """Stable id of one project's function as extracted; a changed function is a new finding."""
    key = f"{target.repo}|{target.path}|{code_hash}"
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def load_known_outside(path: Path = DECISIONS_FILE) -> dict[str, dict[str, Any]]:
    """``"<repo>:<path>"`` -> a person's recorded decision (reason, upstream link, who, when)."""
    if not path.exists():
        return {}
    return dict(json.loads(path.read_text()).get("outside") or {})


def known_decision(
    report: dict[str, Any], known: dict[str, dict[str, Any]]
) -> dict[str, Any] | None:
    """The recorded decision for this finding, if its function has not changed since."""
    entry = known.get(f"{report['repo']}:{report['path']}")
    if entry and entry.get("function_hash") == report["function_hash"]:
        return entry
    return None


def _fmt(value: float | None, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _scene_table(scene: dict[str, Any], bands: list[str]) -> str:
    lines = [
        f"Scene `{scene['item']}` ({scene['date']}, processing baseline {scene['baseline']}, "
        f"offset {scene['offset_dn']:+.0f} DN):",
        "",
        "| Point | Band | Raw DN | Their reflectance | ESA reflectance | Difference |",
        "|---|---|---|---|---|---|",
    ]
    for label, point in scene["points"].items():
        for band in bands:
            row = point["bands"].get(band) or {}
            lines.append(
                f"| {label} | {band} | {_fmt(row.get('raw'), 0)} | {_fmt(row.get('theirs'), 4)} | "
                f"{_fmt(row.get('ours'), 4)} | {_fmt(row.get('difference'), 4)} |"
            )
    lines += [
        "",
        "| Point | NDVI (theirs) | NDVI (ESA) | NIR (theirs) | NIR (ESA) |",
        "|---|---|---|---|---|",
    ]
    for label, point in scene["points"].items():
        lines.append(
            f"| {label} | {_fmt(point.get('ndvi_theirs'))} | {_fmt(point.get('ndvi_ours'))} | "
            f"{_fmt(point.get('nir_theirs'), 4)} | {_fmt(point.get('nir_ours'), 4)} |"
        )
    return "\n".join(lines)


def draft_upstream(report: dict[str, Any], target: Target) -> str:
    """A facts-only draft for the upstream project, built from the numbers in the report."""
    new = next((s for s in report["scenes"] if s["offset_dn"] != 0), None)
    old = next((s for s in report["scenes"] if s["offset_dn"] == 0), None)
    lines = [
        f"`{target.entry}` in `{target.path}` (commit `{target.ref}`) converts `{target.collection}` "
        "pixels with `raw * 0.0001`. From ESA processing baseline 04.00 (25 January 2022) every L2A "
        "value carries BOA_ADD_OFFSET = -1000, and Planetary Computer serves those files unchanged, so "
        "reflectance is `(raw - 1000) / 10000` for those scenes.",
    ]
    if new is not None:
        lines.append("")
        lines.append(
            f"Real pixels, scene `{new['item']}` ({new['date']}, baseline {new['baseline']}), read "
            "from Planetary Computer with the function above, unmodified:"
        )
        lines.append("")
        lines.append("| Point | Band | Raw DN | Function's reflectance | With the offset |")
        lines.append("|---|---|---|---|---|")
        for label, point in new["points"].items():
            for band, row in point["bands"].items():
                if row.get("raw") is None:
                    continue
                lines.append(
                    f"| {label} | {band} | {row['raw']:.0f} | {row['theirs']:.4f} | {row['ours']:.4f} |"
                )
        water = [
            (label, p) for label, p in new["points"].items() if p.get("nir_theirs") is not None
        ]
        for label, p in water:
            if p["nir_ours"] < DARK_WATER_NIR_MAX <= p["nir_theirs"]:
                lines.append("")
                lines.append(
                    f"At {label} the function reads near-infrared reflectance {p['nir_theirs']:.3f}; clear "
                    f"deep water reflects under {DARK_WATER_NIR_MAX} there, and the value with the "
                    f"offset is {p['nir_ours']:.3f}."
                )
                break
    if old is not None and new is not None:
        for label in new["points"]:
            a, b = old["points"].get(label, {}), new["points"][label]
            if a.get("ndvi_theirs") is not None and b.get("ndvi_theirs") is not None:
                lines.append("")
                lines.append(
                    f"Compared with scene `{old['item']}` ({old['date']}, baseline {old['baseline']}, "
                    f"no offset), the function reports NDVI at {label} as {a['ndvi_theirs']:.3f} then "
                    f"{b['ndvi_theirs']:.3f}; with the offset the later value is {b['ndvi_ours']:.3f}."
                )
                break
    if report.get("still_at_head"):
        lines.append("")
        lines.append(
            f"The same function is on `{target.default_branch}` today (same source, checked by hash)."
        )
    lines.append("")
    lines.append(
        "Suggested fix: for `sentinel-2-l2a` items with `s2:processing_baseline` >= 04.00, subtract "
        "1000 from non-zero values before scaling. Key it on the item's baseline, not the date: "
        "Planetary Computer also holds reprocessed 04.00 and 05.00 copies of some 2019 and 2021 "
        "acquisitions, which carry the offset too."
    )
    return "\n".join(lines)


def issue_body(report: dict[str, Any], target: Target, job_url: str | None = None) -> str:
    status = "present" if report["defect"] else "not found"
    head = {
        True: "still on the default branch",
        False: "changed on the default branch",
        None: "default branch not read",
    }[report["still_at_head"]]
    lines = [
        f"## Outside check: {target.name}",
        "",
        f"Project: `{target.repo}`, file `{target.path}`, commit `{target.ref}`; functions "
        f"{', '.join(f'`{f}`' for f in target.functions)} (source hash `{report['function_hash']}`), {head}.",
        f"Finding: the offset defect is **{status}** "
        f"({len(report['defect_on'])} of {len(report['scenes'])} scenes differ by at least {DIFFERENCE_MIN} in reflectance).",
        "",
        "Evidence only. Their function was run unmodified on real Planetary Computer scenes; "
        "the ESA value is the production rule AquaLens uses "
        "(`app.services.satellite.planetary_provider.boa_add_offset_dn`).",
        "",
    ]
    for scene in report["scenes"]:
        lines.append(_scene_table(scene, target.bands))
        lines.append("")
    if job_url:
        lines.append(f"Report: {job_url}/artifacts/reports/outside-check/report.json")
        lines.append("")
    lines.append("### Draft report for the upstream project")
    lines.append("")
    lines += [f"> {line}" if line else ">" for line in draft_upstream(report, target).splitlines()]
    lines += [
        "",
        "Nothing is sent outside GitLab. Upstream Analyst (advisory) checks each statement of the "
        "draft against the evidence. A person decides whether to report it upstream and records "
        f"the decision under `outside` in `backend/truth/watch_decisions.json` by merge request "
        f"(key `{target.repo}:{target.path}`, with `function_hash`); the next run then lists it as known.",
        "",
        f"<!-- fingerprint:{report['fingerprint']} -->",
    ]
    return "\n".join(lines)


# ----------------------------------------------------------------- network: scenes and runs


def _stac_client() -> Any:  # pragma: no cover - network
    import pystac_client

    return pystac_client.Client.open(STAC_URL)


def feature_for(
    client: Any, collection: str, item_id: str
) -> dict[str, Any]:  # pragma: no cover - network
    """One STAC item as the feature dict their function expects (unsigned: their reader signs)."""
    return dict(client.get_collection(collection).get_item(item_id).to_dict())


def newest_clear(
    client: Any, target: Target, days: int = 90
) -> dict[str, Any] | None:  # pragma: no cover - network
    """The newest scene with under 5 % cloud on the target's tile in the last ``days`` days."""
    from datetime import UTC, datetime, timedelta

    end = datetime.now(UTC)
    start = end - timedelta(days=days)
    search = client.search(
        collections=[target.collection],
        intersects={"type": "Point", "coordinates": [target.lon, target.lat]},
        datetime=f"{start:%Y-%m-%d}/{end:%Y-%m-%d}",
        query={"eo:cloud_cover": {"lt": 5}, "s2:mgrs_tile": {"eq": target.mgrs_tile}},
        sortby=[{"field": "properties.datetime", "direction": "desc"}],
        max_items=1,
    )
    items = list(search.items())
    return items[0].to_dict() if items else None


def run_scene(
    sample: Callable[..., dict[str, Any]], feature: dict[str, Any], target: Target
) -> dict[str, Any]:
    """Their entry function on every registered point of one scene, compared with the ESA value."""
    properties = feature.get("properties", {})
    points: dict[str, Any] = {}
    for point in target.points:
        sampled = sample([feature], point["lat"], point["lon"], list(target.bands))
        points[point["label"]] = compare_point(sampled, properties, target.bands)
    return {
        "item": feature.get("id"),
        "date": str(properties.get("datetime", ""))[:10],
        "baseline": properties.get("s2:processing_baseline"),
        "offset_dn": boa_add_offset_dn(properties),
        "points": points,
    }


def check_target(target: Target, client: Any) -> dict[str, Any]:  # pragma: no cover - network
    source = fetch_source(target.repo, target.path, target.ref)
    code = extract(source, target.functions)
    code_hash = function_hash(code)
    try:
        head = extract(
            fetch_source(target.repo, target.path, target.default_branch), target.functions
        )
        head_hash: str | None = function_hash(head)
    except Exception as exc:  # the default branch may have moved the function
        LOGGER.warning("%s: default branch not read (%s)", target.name, exc)
        head_hash = None
    namespace = load_functions(code, f"{target.repo}/{target.path}@{target.ref}")
    sample = namespace[target.entry]
    scenes = [run_scene(sample, feature_for(client, target.collection, target.old_item), target)]
    newest = newest_clear(client, target)
    if newest is not None:
        scenes.append(run_scene(sample, newest, target))
    return build_report(target, code_hash, head_hash, scenes)


def file_issue(
    report: dict[str, Any], target: Target, job_url: str | None
) -> str:  # pragma: no cover - network
    """Create the evidence issue once per fingerprint, then ask Upstream Analyst to check it."""
    pid = os.environ["CI_PROJECT_ID"]
    marker = f"fingerprint:{report['fingerprint']}"
    for issue in _paged(f"/projects/{pid}/issues?state=all&labels={ISSUE_LABEL}"):
        if marker in (issue.get("description") or ""):
            return f"already filed: {issue['web_url']}"
    issue = _api_json(
        "POST",
        f"/projects/{pid}/issues",
        {
            "title": f"Outside check: {target.name} reads Sentinel-2 L2A without the baseline offset",
            "description": issue_body(report, target, job_url),
            "labels": f"{ISSUE_LABEL},science",
        },
    )
    goal = (
        f"Outside Check filed evidence issue #{issue['iid']} (label outside-check): a registered "
        "public project's own function, run unmodified on real scenes, against the ESA offset rule. "
        "Check every statement of the draft report against the evidence tables. Advisory only."
    )
    try:
        session = start_analyst(pid, int(issue["iid"]), goal=goal)
        print("upstream analyst:", session)
    except Exception as exc:
        print("upstream analyst not started:", exc)
    return str(issue["web_url"])


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - network
    parser = argparse.ArgumentParser(prog="python -m app.science.outside_check")
    parser.add_argument("--registry", type=Path, default=REGISTRY_FILE)
    parser.add_argument("--report-dir", type=Path, default=Path("reports/outside-check"))
    parser.add_argument("--file-issue", action="store_true")
    args = parser.parse_args(argv)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    client = _stac_client()
    known = load_known_outside()
    job_url = os.environ.get("CI_JOB_URL")
    reports = []
    for target in load_registry(args.registry):
        report = check_target(target, client)
        reports.append(report)
        decision = known_decision(report, known)
        report["known"] = decision
        (args.report_dir / f"{target.name}.md").write_text(issue_body(report, target, job_url))
        print(
            f"{target.name}: defect {'present' if report['defect'] else 'not found'}; "
            f"still at head: {report['still_at_head']}; "
            f"{'known: ' + str(decision.get('upstream')) if decision else 'not yet decided'}"
        )
        if args.file_issue and report["defect"] and decision is None:
            print("evidence issue:", file_issue(report, target, job_url))
    (args.report_dir / "report.json").write_text(json.dumps(reports, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
