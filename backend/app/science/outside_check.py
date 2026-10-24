"""Outside Check: AquaLens's science checks, pointed at other people's code.

The same defect that broke AquaLens in May 2026 (Sentinel-2 L2A values read without ESA's
BOA_ADD_OFFSET from processing baseline 04.00) is in other open-source projects that read the same
files from the same provider. This check takes a registered public project, fetches the function
that converts pixels at a pinned commit, runs it unmodified on real scenes (one before the offset,
one current), and compares its answer with the production rule AquaLens uses
(:func:`app.services.satellite.planetary_provider.boa_add_offset_dn`). It also asks whether the
same function is still on the project's default branch.

It files one evidence issue per project (label ``outside-check``) with the numbers and a facts-only
draft report for the upstream project, every statement of which is derived from the numbers read
(the size of the difference, whether it is the same on every band, whether the function returns
``raw / 10000``), and asks Upstream Analyst (advisory) to check each statement against the tables.
Nothing leaves GitLab: a person decides whether to report it upstream and records the decision
under ``outside`` in ``backend/truth/watch_decisions.json`` by merge request; the next run then
lists it as known.

The registry (``backend/truth/outside/registry.toml``) names each project, the file and commit,
the functions to extract and the points to sample. Only the named functions are extracted (by
``ast``), and they run in a child process with a scrubbed environment: no token, no CI variable,
nothing of the job's secrets is visible to the other project's code.

A scene nobody could read (an outage, a missing library) is reported as *unread*, never as "not
found": this check watches for the upstream fix, so an outage must not look like one. One broken
target does not stop the others: its error is recorded and the run ends non-zero.

Cost: one STAC lookup and a few single-pixel range requests per point and scene, under a minute.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import logging
import os
import subprocess
import sys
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
# A difference between their reflectance and the ESA value at least this large is a defect, not
# rounding (the baseline offset is 0.1).
DIFFERENCE_MIN = 0.05
# Differences within this of each other count as the same difference on every reading.
UNIFORM_TOLERANCE = 0.002
# The offset ESA adds from baseline 04.00, in reflectance.
OFFSET_REFLECTANCE = 0.1
# Environment variables the other project's code may see: nothing that holds a secret.
KEEP_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "PYTHONPATH", "PROJ_DATA", "GDAL_DATA")
SUBPROCESS_TIMEOUT = 300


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


# ----------------------------------------------------------------- running their code, apart

# The child process: defines the extracted functions with the module-level names they expect,
# calls the entry function once, and prints its answer. It runs with the scrubbed environment of
# :func:`scrubbed_env`, so the other project's code sees no token and no CI variable.
RUNNER = r"""
import json, logging, math, sys
from typing import Any, Dict, List, Optional
job = json.load(sys.stdin)
ns = {"math": math, "logger": logging.getLogger("outside_check.target"), "Any": Any,
      "Dict": Dict, "List": List, "Optional": Optional}
exec(compile(job["code"], job["filename"], "exec"), ns)
out = ns[job["entry"]]([job["feature"]], job["lat"], job["lon"], list(job["bands"]))
print(json.dumps(out, default=str))
"""


def scrubbed_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """Only the variables in :data:`KEEP_ENV`; every token, key and CI variable is left out."""
    source = os.environ if env is None else env
    return {k: v for k, v in source.items() if k in KEEP_ENV}


def isolated_sampler(code: str, filename: str, entry: str) -> Callable[..., dict[str, Any]]:
    """Their entry function as a callable that runs it in a child process, apart from this one."""

    def sample(
        features: list[dict[str, Any]], lat: float, lon: float, bands: list[str]
    ) -> dict[str, Any]:
        job = {
            "code": code,
            "filename": filename,
            "entry": entry,
            "feature": features[0],
            "lat": lat,
            "lon": lon,
            "bands": bands,
        }
        try:
            done = subprocess.run(
                [sys.executable, "-c", RUNNER],
                input=json.dumps(job, default=str),
                capture_output=True,
                text=True,
                env=scrubbed_env(),
                timeout=SUBPROCESS_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"error": f"timed out after {SUBPROCESS_TIMEOUT} s", "values": {}}
        if done.returncode != 0:
            tail = (done.stderr or "").strip().splitlines()[-1:] or ["no output"]
            return {"error": f"exit {done.returncode}: {tail[0][:200]}", "values": {}}
        try:
            answer = json.loads(done.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"error": "no JSON answer", "values": {}}
        if not isinstance(answer, dict):
            return {"error": "no JSON answer", "values": {}}
        return answer

    return sample


# ----------------------------------------------------------------- comparing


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
    if error := sampled.get("error"):
        out["error"] = str(error)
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


def readings(scene: dict[str, Any]) -> list[dict[str, float]]:
    """Every band row of the scene that was actually read."""
    return [
        row
        for point in scene["points"].values()
        for row in point["bands"].values()
        if row.get("raw") is not None
    ]


def verdict(scene: dict[str, Any]) -> bool | None:
    """True when a reading differs from the ESA value by at least :data:`DIFFERENCE_MIN`; False
    when readings exist and none does; None when nothing was read."""
    rows = readings(scene)
    if not rows:
        return None
    return any(abs(r["difference"]) >= DIFFERENCE_MIN for r in rows)


def uniform_difference(scene: dict[str, Any]) -> float | None:
    """The one difference every reading shows (within :data:`UNIFORM_TOLERANCE`), else None."""
    rows = readings(scene)
    if not rows:
        return None
    diffs = [r["difference"] for r in rows]
    if max(diffs) - min(diffs) > UNIFORM_TOLERANCE:
        return None
    return round(sum(diffs) / len(diffs), 4)


def returns_raw_over_10000(scene: dict[str, Any]) -> bool:
    """True when their reflectance equals ``raw / 10000`` on every reading."""
    rows = readings(scene)
    return bool(rows) and all(abs(r["theirs"] - r["raw"] / 10000.0) < 1e-6 for r in rows)


def build_report(
    target: Target,
    code_hash: str,
    head_hash: str | None,
    scenes: list[dict[str, Any]],
) -> dict[str, Any]:
    present = [s["item"] for s in scenes if verdict(s)]
    unread = [s["item"] for s in scenes if verdict(s) is None]
    read = [s for s in scenes if verdict(s) is not None]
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
        "unread": unread,
        # "Not found" needs at least one read scene that carries an offset: on a pre-offset scene the
        # function is right by construction, so that alone says nothing about today's code (Duo on MR 175).
        "defect": True if present else (False if any(s["offset_dn"] != 0 for s in read) else None),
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


# ----------------------------------------------------------------- words, from the numbers


def _fmt(value: float | None, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _scene_table(scene: dict[str, Any], bands: list[str]) -> str:
    lines = [
        f"Scene `{scene['item']}` ({scene['date'] or 'no date'}, processing baseline "
        f"{scene['baseline'] or 'unknown'}, offset {scene['offset_dn']:+.0f} DN): "
        f"{len(readings(scene))} readings.",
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
    errors = {label: p["error"] for label, p in scene["points"].items() if p.get("error")}
    for label, error in errors.items():
        lines.append(f"| {label} | | not read | | | {error} |")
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


def finding(report: dict[str, Any]) -> str:
    """One line on what the numbers show, derived from them; "unread" when nothing was read."""
    if report["defect"] is None:
        return (
            "unread: no scene with the offset could be read, so nothing is known about the function "
            "on today's data"
        )
    offset_scenes = [s for s in report["scenes"] if s["offset_dn"] != 0 and verdict(s)]
    if not offset_scenes:
        return "not found: their values equal the ESA values on every reading"
    scene = offset_scenes[-1]
    same = uniform_difference(scene)
    if same is not None:
        return (
            f"their reflectance differs from the ESA value by {same:+.4f} on every reading of "
            f"scene {scene['item']} (baseline {scene['baseline']})"
        )
    diffs = [r["difference"] for r in readings(scene)]
    return (
        f"their reflectance differs from the ESA value by {min(diffs):+.4f} to {max(diffs):+.4f} "
        f"on scene {scene['item']} (baseline {scene['baseline']})"
    )


def draft_upstream(report: dict[str, Any], target: Target) -> str:
    """A facts-only draft for the upstream project. Every sentence is derived from a number in the
    report; sentences whose condition the numbers do not meet are left out."""
    offset_scenes = [s for s in report["scenes"] if s["offset_dn"] != 0 and readings(s)]
    plain_scenes = [s for s in report["scenes"] if s["offset_dn"] == 0 and readings(s)]
    new = offset_scenes[-1] if offset_scenes else None
    old = plain_scenes[0] if plain_scenes else None
    lines = [
        f"`{target.entry}` in `{target.path}` (commit `{target.ref}`) was run unmodified on real "
        f"`{target.collection}` pixels from Planetary Computer, and its reflectance compared with "
        "the value ESA's product metadata defines for the scene's processing baseline "
        "(BOA_ADD_OFFSET = -1000 from baseline 04.00; none before)."
    ]
    if new is not None:
        lines.append("")
        lines.append(
            f"Scene `{new['item']}` ({new['date']}, baseline {new['baseline']}, offset "
            f"{new['offset_dn']:+.0f} DN):"
        )
        lines.append("")
        lines.append("| Point | Band | Raw DN | Function's reflectance | ESA reflectance |")
        lines.append("|---|---|---|---|---|")
        for label, point in new["points"].items():
            for band, row in point["bands"].items():
                if row.get("raw") is None:
                    continue
                lines.append(
                    f"| {label} | {band} | {row['raw']:.0f} | {row['theirs']:.4f} | {row['ours']:.4f} |"
                )
        same = uniform_difference(new)
        if same is not None and abs(same) >= DIFFERENCE_MIN:
            lines.append("")
            lines.append(
                f"The function's reflectance differs from the ESA value by {same:+.4f} on every one "
                f"of the {len(readings(new))} readings."
            )
            if abs(same - OFFSET_REFLECTANCE) <= UNIFORM_TOLERANCE:
                lines.append(
                    "That is the baseline offset: 1000 DN, or 0.1 in reflectance, which ESA adds "
                    "from processing baseline 04.00 and Planetary Computer serves unchanged."
                )
        if returns_raw_over_10000(new):
            lines.append("")
            lines.append(
                "On every reading the function's reflectance equals `raw / 10000`; for this "
                "baseline the ESA value is `(raw - 1000) / 10000`."
            )
        for label, p in new["points"].items():
            nir_t, nir_o = p.get("nir_theirs"), p.get("nir_ours")
            if nir_t is not None and nir_o is not None and nir_o < DARK_WATER_NIR_MAX <= nir_t:
                lines.append("")
                lines.append(
                    f"At {label} the function reads near-infrared reflectance {nir_t:.3f}; clear deep "
                    f"water reflects under {DARK_WATER_NIR_MAX} there, and the ESA value is "
                    f"{nir_o:.3f}."
                )
                break
    if old is not None:
        if all(r["difference"] == 0 for r in readings(old)):
            lines.append("")
            lines.append(
                f"On scene `{old['item']}` ({old['date']}, baseline {old['baseline']}, no offset) "
                f"the function and the ESA value agree on all {len(readings(old))} readings."
            )
        if new is not None:
            for label in new["points"]:
                a, b = old["points"].get(label, {}), new["points"][label]
                if a.get("ndvi_theirs") is not None and b.get("ndvi_theirs") is not None:
                    lines.append("")
                    lines.append(
                        f"NDVI at {label}: the function reports {a['ndvi_theirs']:.3f} "
                        f"({old['date']}) then {b['ndvi_theirs']:.3f} ({new['date']}); from the ESA "
                        f"values the later figure is {b['ndvi_ours']:.3f}."
                    )
                    break
    if report.get("still_at_head"):
        lines.append("")
        lines.append(
            f"The same function is on `{target.default_branch}` today (same source, checked by hash)."
        )
    if (
        new is not None
        and (same := uniform_difference(new)) is not None
        and abs(same - OFFSET_REFLECTANCE) <= UNIFORM_TOLERANCE
        and returns_raw_over_10000(new)
    ):
        lines.append("")
        lines.append(
            "Suggested fix: for `sentinel-2-l2a` items with `s2:processing_baseline` >= 04.00, "
            "subtract 1000 from non-zero values before scaling. Key it on the item's baseline, not "
            "the date: Planetary Computer also holds reprocessed 04.00 and 05.00 copies of some 2019 "
            "and 2021 acquisitions, which carry the offset too."
        )
    return "\n".join(lines)


def issue_title(report: dict[str, Any], target: Target) -> str:
    offset_scenes = [s for s in report["scenes"] if s["offset_dn"] != 0 and verdict(s)]
    if offset_scenes and (same := uniform_difference(offset_scenes[-1])) is not None:
        return (
            f"Outside check: {target.name} reads Sentinel-2 L2A reflectance {same:+.3f} from the "
            f"ESA value on baseline {offset_scenes[-1]['baseline']}"
        )
    return f"Outside check: {target.name}: Sentinel-2 L2A reflectance differs from the ESA value"


def issue_body(report: dict[str, Any], target: Target, job_url: str | None = None) -> str:
    status = {True: "present", False: "not found", None: "unread"}[report["defect"]]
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
        f"Finding: **{status}**. {finding(report)[0].upper() + finding(report)[1:]}. "
        f"{len(report['defect_on'])} of {len(report['scenes'])} scenes differ by at least "
        f"{DIFFERENCE_MIN}; {len(report['unread'])} unread.",
        "",
        "Evidence only. Their function was run unmodified, in a child process with no token, on "
        "real Planetary Computer scenes; the ESA value is the production rule AquaLens uses "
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


def no_scene(target: Target, days: int = 90) -> dict[str, Any]:
    """A placeholder for the newest scene when the tile had no clear scene: unread, with the reason."""
    return {
        "item": f"no clear scene on {target.mgrs_tile} in the last {days} days",
        "date": "",
        "baseline": None,
        "offset_dn": -1000.0,  # today's data carries the offset; nothing of it could be read
        "points": {p["label"]: {"bands": {}, "error": "no clear scene"} for p in target.points},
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
    sample = isolated_sampler(code, f"{target.repo}/{target.path}@{target.ref}", target.entry)
    scenes = [run_scene(sample, feature_for(client, target.collection, target.old_item), target)]
    newest = newest_clear(client, target)
    if newest is not None:
        scenes.append(run_scene(sample, newest, target))
    else:
        scenes.append(no_scene(target))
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
            "title": issue_title(report, target),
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


def run(
    targets: list[Target],
    client: Any,
    report_dir: Path,
    *,
    file_issues: bool,
    known: dict[str, dict[str, Any]],
    job_url: str | None,
    check: Callable[[Target, Any], dict[str, Any]] = check_target,
    file: Callable[[dict[str, Any], Target, str | None], str] = file_issue,
) -> int:
    """Every target, each on its own: an error on one is recorded and the others still run.

    Exit 0 when every target was read; 1 when a target failed or its newest scene was unread.
    """
    report_dir.mkdir(parents=True, exist_ok=True)
    reports: list[dict[str, Any]] = []
    problems = 0
    for target in targets:
        try:
            report = check(target, client)
        except Exception as exc:
            LOGGER.error("%s: %s", target.name, exc)
            reports.append({"target": target.name, "repo": target.repo, "error": str(exc)})
            print(f"{target.name}: error: {exc}")
            problems += 1
            continue
        decision = known_decision(report, known)
        report["known"] = decision
        reports.append(report)
        (report_dir / f"{target.name}.md").write_text(issue_body(report, target, job_url))
        status = {True: "present", False: "not found", None: "unread"}[report["defect"]]
        print(
            f"{target.name}: defect {status}; still at head: {report['still_at_head']}; "
            f"{'known: ' + str(decision.get('upstream')) if decision else 'not yet decided'}"
        )
        if report["defect"] is None or (
            report["scenes"] and report["scenes"][-1]["item"] in report["unread"]
        ):
            problems += 1  # the newest scene was not read: the run says nothing about today
        if file_issues and report["defect"] and decision is None:
            print("evidence issue:", file(report, target, job_url))
    (report_dir / "report.json").write_text(json.dumps(reports, indent=1, default=str))
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - network
    parser = argparse.ArgumentParser(prog="python -m app.science.outside_check")
    parser.add_argument("--registry", type=Path, default=REGISTRY_FILE)
    parser.add_argument("--report-dir", type=Path, default=Path("reports/outside-check"))
    parser.add_argument("--file-issue", action="store_true")
    args = parser.parse_args(argv)
    return run(
        load_registry(args.registry),
        _stac_client(),
        args.report_dir,
        file_issues=args.file_issue,
        known=load_known_outside(),
        job_url=os.environ.get("CI_JOB_URL"),
    )


if __name__ == "__main__":
    raise SystemExit(main())
