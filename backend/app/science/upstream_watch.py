"""Upstream Watch: is the real world still compatible with AquaLens's science?

Run on a schedule (monitor stage). For each watched site it takes the newest
Sentinel-2 L2A scene, runs the *production* science on it and checks the same
physics invariants as Earth Truth. It also records every ESA processing
baseline seen in the catalog, because a new baseline is exactly the kind of
upstream change that silently broke AquaLens in 2022.

When something fails it files (or updates) ONE GitLab issue labelled
``earth-truth`` containing evidence only: numbers, scene ids, baselines, links,
and the true-colour picture of each failing lake from the scene that was read.
It does not diagnose. On a new issue it asks Upstream Analyst, an advisory flow
that only posts a note, to classify the evidence (provider change, science
defect or real water change) through GitLab's flows API, so the issue arrives
analysed. A person decides what happens next: moving the issue to In progress
starts Science Triage (Assisted autonomy).

A failing check that a person has recorded as a known condition of that lake on
that scene, with the reason, in ``backend/truth/watch_decisions.json`` is reported
as known and does not file anything. A decision covers only the scene it names: a
newer scene that fails the same check is new evidence and goes back to a person. Closing an issue is not such a decision: a failure that
was only reported on a closed issue, and is not recorded, stays in the go-ahead
inbox (ci/decision_brief.py) until a person decides.

Usage (from ``backend/``)::

    python -m app.science.upstream_watch [--days 30] [--report-dir reports/upstream-watch] [--file-issue]

``--file-issue`` needs ``GITLAB_TOKEN``, ``CI_API_V4_URL`` and ``CI_PROJECT_ID``.
Network: Planetary Computer STAC + COG range reads (~7 small windows per site).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from app.science import invariants as inv
from app.science import provider_contract as pc
from app.science.golden import STAC_URL, TRUTH_DIR, Site, load_sites
from app.science.scene import SceneCut
from app.services.confidence import Confidence
from app.services.indices import IndexBundle
from app.services.satellite.base import BandStack, NoClearViewError
from app.utils.scene_image import scene_image

KNOWN_BASELINES = {
    "02.12",
    "02.13",
    "02.14",
    "03.00",
    "03.01",
    "04.00",
    "05.00",
    "05.09",
    "05.10",
    "05.11",
    # Checked 2026-10-14 after the BOA offset fix (#1): at the calm Erie central site, clear 05.12
    # and 05.13 scenes floor at 1,032-1,103 DN in B08 like 05.11 (1,002-1,006; 03.00: 1), so they
    # carry the same -1000 DN offset, and dark-water NIR p10 after it is 0.006-0.018.
    "05.12",
    "05.13",
}
"""Processing baselines AquaLens has been checked against (reference scenes + catalog review)."""

ISSUE_LABEL = "earth-truth"
ISSUE_TITLE = "Earth Truth: upstream check failing on live Sentinel-2 imagery"
PROVIDER_LABEL = "provider-contract"
PROVIDER_TITLE = (
    "Data provider contract: Planetary Computer no longer delivers what AquaLens assumes"
)
ANALYST = "AquaLens · Upstream Analyst"
EXPECTATIONS_FILE = TRUTH_DIR / "expectations.json"
DECISIONS_FILE = TRUTH_DIR / "watch_decisions.json"
CONFIDENCE_FIELDS = (
    "level",
    "reasons",
    "swir_water_p50",
    "cloud_fraction",
    "hazard_ci",
    "chla_ug_l",
)
SCENE_FIELDS = (
    "platform",
    "s2:mgrs_tile",
    "s2:processing_baseline",
    "eo:cloud_cover",
    "s2:water_percentage",
    "s2:nodata_pixel_percentage",
)


@dataclass(slots=True)
class LiveResult:
    site: str
    item_id: str | None
    acquired: str | None
    baseline: str | None
    score: float | None = None
    level: str | None = None
    invariants: list[inv.InvariantResult] = field(default_factory=list)
    error: str | None = None
    skipped: str | None = None
    """Set when there was nothing to check (e.g. no clear scene); not a failure."""
    diagnostics: dict[str, Any] = field(default_factory=dict)
    """Read-only scene evidence from :func:`scene_diagnostics`; empty when not collected."""
    contract: list[pc.ContractCheck] = field(default_factory=list)
    """The data provider contract on this scene (:mod:`app.science.provider_contract`)."""

    @property
    def failing(self) -> list[inv.InvariantResult]:
        return [r for r in self.invariants if not r.passed]


def watched_sites() -> list[Site]:
    """Water reference sites, one per location, named by place (live data has no reference year)."""
    by_place: dict[tuple[float, float], Site] = {}
    for s in load_sites():
        if s.kind == "water" and "invariants" in s.roles:
            place = re.sub(r"_\d{4}$", "", s.id)
            by_place.setdefault((round(s.lon, 3), round(s.lat, 3)), replace(s, id=place))
    return list(by_place.values())


CANDIDATE_SCENES = 5


def first_clear(items: list[Any], read: Callable[[Any], Any]) -> tuple[Any, Any] | None:
    """The newest item whose scene has a clear view of the lake, read with ``read``; else None.

    Mirrors production scene choice: scene-level cloud cover says nothing about the lake itself, and
    a lake hidden by cloud is not a science failure (``NoClearViewError``), so try the next scene.
    """
    for item in items:
        try:
            return item, read(item)
        except NoClearViewError:
            continue
    return None


def _clean(value: Any) -> Any:
    """JSON-safe copy: NaN and ±inf become None and numpy scalars become Python numbers."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _percentiles(values: np.ndarray, qs: tuple[int, ...]) -> dict[str, float | None]:
    """Percentiles ``p<q>`` of the finite ``values``; None for each when there are none. O(n)."""
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return {f"p{q}": None for q in qs}
    return {f"p{q}": float(p) for q, p in zip(qs, np.percentile(finite, qs), strict=True)}


def _dn_floor(dn: np.ndarray) -> dict[str, float | None]:
    """Minimum and low percentiles of raw DNs over water; None when there are no water pixels."""
    return {"min": float(dn.min()) if dn.size else None, **_percentiles(dn, (1, 10, 50))}


def _fmt(value: float | None, spec: str) -> str:
    """``value`` formatted with ``spec``, or an em dash when it is missing."""
    return "—" if value is None else format(value, spec)


def reference_for(place: str, path: Path = EXPECTATIONS_FILE) -> dict[str, Any] | None:
    """The approved ``<place>_<year>`` entries (score, level, indices) of ``expectations.json``.

    Read-only. None when the file is missing or unreadable or no entry matches, so the report
    still builds where ``backend/truth`` is not present.
    """
    try:
        sites = json.loads(path.read_text())["sites"]
    except (OSError, KeyError, ValueError):
        return None
    keep = ("score", "level", "water_fraction", "indices")
    found = {
        key: {k: entry.get(k) for k in keep}
        for key, entry in sorted(sites.items())
        if isinstance(entry, dict) and re.sub(r"_\d{4}$", "", key) == place
    }
    return found or None


def scene_diagnostics(
    cut: SceneCut,
    stack: BandStack,
    bundle: IndexBundle,
    confidence: Confidence,
    reference: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read-only scene evidence for classifying a failure: provider, science or water.

    Open water absorbs near and shortwave infrared, so its raw B08 and B11 digital numbers (DN)
    sit near the ESA BOA_ADD_OFFSET floor (1,000 DN from processing baseline 04.00, see
    ``boa_add_offset_dn``) and reflectance is ``max(DN - 1000, 0) / 10 000``. The B08 DN floor
    over water, the share of water pixels clipped to exactly 0 by that offset, and the NDCI,
    NDTI and confidence reasons (glint or haze guard) tell an offset or scale change (provider),
    a masking or alignment defect (science) and turbid or hazy water apart. Nothing here feeds a
    score: ``stack``, ``bundle`` and ``confidence`` are only read. Raw B08 and B11 are aligned to
    the 10 m target grid with ``align_to_grid`` so they pair with ``stack``. Only summary
    statistics are returned. O(n) in pixels.
    """
    from app.services.indices import water_mask
    from app.services.satellite.planetary_provider import align_to_grid, boa_add_offset_dn

    water = water_mask(stack)
    offset = boa_add_offset_dn(cut.properties)

    def dn_over_water(key: str) -> np.ndarray:
        dn = align_to_grid(cut.dn[key], cut.grids[key], cut.target_grid, 0)
        dn = dn.astype(np.float64)[water]
        return np.asarray(dn[dn != 0], dtype=np.float64)

    b08, b11 = dn_over_water("B08"), dn_over_water("B11")
    clipped = float(np.mean(b08 + offset <= 0)) if b08.size else None
    summary = confidence.as_dict()
    result: dict[str, Any] = _clean(
        {
            "indices": {
                **{a.name.name: a.value for a in bundle.aggregates},
                "water_fraction": bundle.water_fraction,
                "water_pixels": bundle.water_pixels,
                "scored_pixels": bundle.scored_pixels,
                "shoreline_only": bundle.shoreline_only,
            },
            "confidence": {k: summary[k] for k in CONFIDENCE_FIELDS},
            "b08_dn_floor": _dn_floor(b08),
            "b11_dn_floor": _dn_floor(b11),
            "offset_dn_applied": offset,
            "clipped_water_fraction": clipped,
            "nir_percentiles": _percentiles(stack.nir[water], (1, 10, 50, 90)),
            "swir_p50": _percentiles(stack.swir[water], (50,))["p50"],
            "scene": {k: cut.properties.get(k) for k in SCENE_FIELDS},
            "reference": reference,
        }
    )
    return result


def check_site(site: Site, days: int, client: Any) -> LiveResult:  # pragma: no cover - network
    import planetary_computer

    from app.science.fetch import fetch_cut
    from app.services.confidence import assess
    from app.services.indices import compute_all, water_mask
    from app.services.risk_model import score_risk
    from app.services.satellite.planetary_provider import bandstack_from_cut

    end = datetime.now(UTC).date()
    window = f"{(end - timedelta(days=days)).isoformat()}/{end.isoformat()}"
    items = list(
        client.search(
            collections=["sentinel-2-l2a"],
            intersects=site.geometry,
            datetime=window,
            query={"eo:cloud_cover": {"lt": 20}},
            sortby=[{"field": "properties.datetime", "direction": "desc"}],
            max_items=CANDIDATE_SCENES,
        ).items()
    )
    if not items:
        return LiveResult(
            site.id, None, None, None, skipped=f"no scene with <20% cloud in {window}"
        )

    def read(item: Any) -> tuple[SceneCut, BandStack]:
        cut = fetch_cut(item, site.geometry)
        return cut, bandstack_from_cut(cut)

    try:
        found = first_clear(
            [planetary_computer.sign(i) for i in items],
            read,
        )
    except Exception as exc:
        return LiveResult(site.id, None, None, None, error=f"{type(exc).__name__}: {exc}")
    if found is None:
        return LiveResult(
            site.id, None, None, None,
            skipped=f"cloud over the lake in all {len(items)} recent scenes ({window})",
        )  # fmt: skip
    item, (cut, stack) = found
    res = LiveResult(
        site.id,
        item.id,
        item.properties.get("datetime"),
        item.properties.get("s2:processing_baseline"),
    )
    try:
        bundle = compute_all(stack)
        risk = score_risk(bundle.aggregates)
        water = water_mask(stack)
        res.score, res.level = round(risk.score * 100, 1), risk.level.value
        bands = {k: getattr(stack, k) for k in ("blue", "green", "red", "red_edge", "nir", "swir")}
        res.invariants = [
            inv.dark_water_nir(stack.nir, water),
            inv.dark_water_swir(stack.swir, water),
            inv.reflectance_bounds(bands, stack.valid_mask),
        ]
        try:
            res.diagnostics = scene_diagnostics(
                cut, stack, bundle, assess(stack, bundle), reference_for(site.id)
            )
        except Exception as exc:  # evidence only: a missing diagnostic is not a failure
            res.diagnostics = {"error": f"{type(exc).__name__}: {exc}"}
        try:
            res.contract = pc.check_scene(item, cut, stack, client)
        except Exception as exc:  # evidence only: an unread contract is reported, not failed
            print(f"provider contract not read for {site.id}: {exc}", file=sys.stderr)
    except Exception as exc:
        res.error = f"{type(exc).__name__}: {exc}"
    return res


def recent_baselines(days: int, client: Any) -> dict[str, int]:  # pragma: no cover - network
    """Count processing baselines among recent items over the watched sites."""
    end = datetime.now(UTC).date()
    window = f"{(end - timedelta(days=days)).isoformat()}/{end.isoformat()}"
    counts: dict[str, int] = {}
    for site in watched_sites():
        for it in client.search(
            collections=["sentinel-2-l2a"], intersects=site.geometry, datetime=window, max_items=20
        ).items():
            b = str(it.properties.get("s2:processing_baseline"))
            counts[b] = counts.get(b, 0) + 1
    return counts


def load_known(path: Path = DECISIONS_FILE) -> dict[str, dict[str, Any]]:
    """``"<site>:<check>"`` -> the recorded decision (scene, reason, who, when, issue)."""
    if not path.exists():
        return {}
    return dict(json.loads(path.read_text()).get("known") or {})


def load_known_provider(path: Path = DECISIONS_FILE) -> dict[str, dict[str, Any]]:
    """Provider clause -> a person's decision that its break is a known condition (with reason)."""
    if not path.exists():
        return {}
    return dict(json.loads(path.read_text()).get("provider") or {})


def provider_fingerprint(names: list[str]) -> str:
    """Stable id of which provider clauses break (not the values or scenes); "" when none."""
    if not names:
        return ""
    return hashlib.sha256("|".join(f"provider:{n}" for n in sorted(names)).encode()).hexdigest()[
        :12
    ]


def provider_report(results: list[LiveResult], known: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The data provider contract over all watched lakes: which clauses break, where, and whether
    AquaLens's own results are affected. A break a person recorded as known is listed as known and
    does not make the contract unhealthy. Reporting only. O(lakes x clauses).
    """
    clauses: dict[str, dict[str, Any]] = {}
    described: set[str] = set()  # clauses whose expected/detail come from a check that was read
    for r in results:
        for c in r.contract:
            entry = clauses.setdefault(
                c.name,
                {
                    "name": c.name,
                    "severity": c.severity,
                    "expected": c.expected,
                    "detail": c.detail,
                    "passing": [],
                    "failing": [],
                    "unread": [],
                    "examined": 0,
                    "examined_lakes": [],
                },
            )
            if c.examined:  # the clause had real cases to test on this lake
                entry["examined"] += c.examined
                entry["examined_lakes"].append(r.site)
            if not c.unread and c.name not in described:
                entry["expected"], entry["detail"] = c.expected, c.detail
                described.add(c.name)
            if c.unread:  # neither a pass nor a break: it was not checked on this lake
                entry["unread"].append(r.site)
            elif c.passed:
                entry["passing"].append(r.site)
            else:
                entry["failing"].append(
                    {
                        "site": r.site,
                        "scene": r.item_id,
                        "baseline": r.baseline,
                        "observed": c.observed,
                    }
                )
    broken = sorted(
        name for name, c in clauses.items() if c["failing"] and c["severity"] == pc.BREAK
    )
    unknown = [name for name in broken if name not in known]
    return {
        "checked": bool(clauses),
        "healthy": not unknown,
        "breaks": broken,
        "unknown_breaks": unknown,
        "known": {name: known[name] for name in broken if name in known},
        "affects_aqualens": any(
            c.affects_aqualens and not c.passed and not c.unread
            for r in results
            for c in r.contract
        ),
        "fingerprint": provider_fingerprint(unknown),
        "clauses": [clauses[name] for name in sorted(clauses)],
    }


def build_report(
    results: list[LiveResult],
    baselines: dict[str, int],
    known: dict[str, dict[str, Any]] | None = None,
    known_provider: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    known = load_known() if known is None else known
    known_provider = load_known_provider() if known_provider is None else known_provider
    new = sorted(b for b in baselines if b not in KNOWN_BASELINES)
    unknown = [replace(r, invariants=_unknown(r, known)) for r in results]
    failing = [r for r in unknown if r.failing]
    errors = [r for r in results if r.error]
    return {
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sites": [
            {
                "site": r.site,
                "item_id": r.item_id,
                "acquired": r.acquired,
                "processing_baseline": r.baseline,
                "score": r.score,
                "level": r.level,
                "error": r.error,
                "skipped": r.skipped,
                "invariants": [
                    {**i.as_dict(), "known": _known_reason(r, i.name, known)} for i in r.invariants
                ],
                "diagnostics": _clean(r.diagnostics),
                "contract": [c.as_dict() for c in r.contract],
            }
            for r in results
        ],
        "provider": provider_report(results, known_provider),
        "baselines_seen": baselines,
        "new_baselines": new,
        "healthy": not failing and not new and not errors,
        "fingerprint": fingerprint(unknown, new),
        "scene_key": scene_key(unknown, new),
    }


def _known_reason(r: LiveResult, check: str, known: dict[str, dict[str, Any]]) -> str | None:
    """The recorded reason when a person decided this check on this very scene, else None."""
    decision = known.get(f"{r.site}:{check}")
    if decision and r.item_id and decision.get("scene") == r.item_id:
        return str(decision.get("reason") or "") or None
    return None


def _unknown(r: LiveResult, known: dict[str, dict[str, Any]]) -> list[inv.InvariantResult]:
    """The site's checks without the failing ones a person recorded as known on this scene."""
    return [i for i in r.invariants if i.passed or _known_reason(r, i.name, known) is None]


def fingerprint(results: list[LiveResult], new_baselines: list[str]) -> str:
    """Stable id of *what* is failing (not the values), to avoid duplicate issues."""
    keys = sorted(f"{r.site}:{i.name}" for r in results for i in r.failing) + [
        f"baseline:{b}" for b in new_baselines
    ]
    return hashlib.sha256("|".join(keys).encode()).hexdigest()[:12]


def scene_key(results: list[LiveResult], new_baselines: list[str]) -> str:
    """Stable id of *which scenes* fail, so that one scene is reported once.

    ``fingerprint`` says what fails; this key also names the Sentinel-2 item read for each failing
    site. The watch re-reads the newest clear scene of every site on every run, so an unchanged
    scene keeps its key and a new acquisition of a still-failing site changes it (new evidence).
    Values are left out, as in ``fingerprint``. A new baseline has no scene and enters as
    ``baseline:<b>``. When nothing fails and there is no new baseline (an error-only report) there
    is no scene to name: the key is the empty string, so a recurring error is never taken for a
    reported scene. Reporting only: no score, level or invariant depends on it. O(n) in the results.
    Plan: Science triage note on issue #9, "Upstream Watch, one scene filed once".
    """
    keys = sorted(f"{r.site}:{i.name}:{r.item_id}" for r in results for i in r.failing) + [
        f"baseline:{b}" for b in new_baselines
    ]
    return hashlib.sha256("|".join(keys).encode()).hexdigest()[:12] if keys else ""


def already_reported(key: str, texts: Iterable[str]) -> bool:
    """True if ``texts`` hold the scene key as ``issue_body`` writes it. O(total length).

    An empty key (error-only report) names no scene and is never reported.
    """
    marker = f"scene key: `{key}`"
    return bool(key) and any(marker in text for text in texts)


def picture_sites(report: dict[str, Any]) -> list[dict[str, Any]]:
    """The sites whose picture belongs in the issue: those with a failing invariant."""
    return [
        s
        for s in report["sites"]
        if s.get("item_id") and any(not i["passed"] for i in s["invariants"])
    ]


def issue_body(report: dict[str, Any], pictures: dict[str, str] | None = None) -> str:
    """The evidence issue. ``pictures`` maps a site to the Markdown of its picture."""
    checked = f"Checked at: `{report['checked_at']}` · fingerprint: `{report['fingerprint']}`"
    if report["scene_key"]:
        checked += f" · scene key: `{report['scene_key']}`"
    lines = [
        "Upstream Watch ran the **production** AquaLens science on the newest Sentinel-2 scene of each watched",
        "site and checked the Earth Truth physics invariants. This issue contains evidence only; it does not",
        "diagnose. Upstream Analyst (advisory) is asked to classify it. To start Science Triage, a science",
        "owner moves this issue to **In progress**.",
        "",
        checked,
        "",
        "| Site | Scene | Acquired | Baseline | Score | Level | Failing invariants (value / limit) |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in report["sites"]:
        bad = [i for i in s["invariants"] if not i["passed"] and not i.get("known")]
        skipped = f"skipped: {s['skipped']}" if s.get("skipped") else None
        cell = "; ".join(f"`{i['name']}` {i['value']:.3f} / {i['threshold']:.3f}" for i in bad) or (
            s["error"] or skipped or "—"
        )
        lines.append(
            f"| {s['site']} | `{s['item_id']}` | {str(s['acquired'])[:10]} | {s['processing_baseline']} | "
            f"{s['score']} | {s['level']} | {cell} |"
        )
    if pictures:
        lines += ["", "What the satellite saw (true colour, the scene that was checked):", ""]
        for s in report["sites"]:
            if markdown := pictures.get(s["site"]):
                lines += [
                    f"**{s['site']}** · {str(s['acquired'])[:10]} · baseline {s['processing_baseline']}",
                    "",
                    markdown,
                    "",
                ]
    lines += [
        "",
        f"Processing baselines seen in the last window: `{json.dumps(report['baselines_seen'], sort_keys=True)}`",
    ]
    if report["new_baselines"]:
        lines.append(
            f"**New baselines never checked by Earth Truth:** {', '.join(report['new_baselines'])}"
        )
    with_diagnostics = [s for s in report["sites"] if s.get("diagnostics")]
    if with_diagnostics:
        lines += [
            "",
            "Diagnostics (evidence only, not a classification):",
            "",
            "| Site | Baseline | B08 DN min / p10 | Clipped share | NDCI | NDTI "
            "| Confidence | Reasons |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for s in with_diagnostics:
            d = s["diagnostics"]
            idx, conf, b08 = (d.get(k) or {} for k in ("indices", "confidence", "b08_dn_floor"))
            reasons = "; ".join(conf.get("reasons") or []) or d.get("error") or "—"
            lines.append(
                f"| {s['site']} | {s['processing_baseline']} | "
                f"{_fmt(b08.get('min'), '.0f')} / {_fmt(b08.get('p10'), '.0f')} | "
                f"{_fmt(d.get('clipped_water_fraction'), '.3f')} | "
                f"{_fmt(idx.get('NDCI'), '.4f')} | {_fmt(idx.get('NDTI'), '.4f')} | "
                f"{conf.get('level') or '—'} | {str(reasons).replace('|', '/')} |"
            )
    return "\n".join(lines) + "\n"


def provider_issue_body(report: dict[str, Any]) -> str:
    """The data provider evidence issue: what AquaLens assumes, what the provider delivered,
    whether AquaLens's results are affected, and a facts-only draft for the provider. O(clauses)."""
    prov = report["provider"]
    lines = [
        "Upstream Watch checks the data provider contract on the scene it reads for each watched",
        "lake: the facts about Planetary Computer's Sentinel-2 L2A files that AquaLens's science",
        "relies on (`backend/app/science/provider_contract.py`). This issue contains evidence only.",
        "Upstream Analyst (advisory) is asked to review it. A person decides whether to report it",
        "to the provider and records the decision.",
        "",
        f"Checked at: `{report['checked_at']}` · provider fingerprint: `{prov['fingerprint']}`",
    ]
    if report.get("job_url"):
        lines.append(
            f"Watch report: {report['job_url']}/artifacts/file/reports/upstream-watch/report.json"
        )
    lines += [
        "",
        "| Clause | Expected | Lakes failing | Observed (first lake) |",
        "|---|---|---|---|",
    ]
    for c in prov["clauses"]:
        unread = c.get("unread") or []
        if not c["failing"] and not unread:
            continue
        mark = "" if c["severity"] == pc.BREAK else " (information)"
        total = len(c["failing"]) + len(c["passing"]) + len(unread)
        count = f"{len(c['failing'])} of {total}" + (f" ({len(unread)} not read)" if unread else "")
        first = c["failing"][0] if c["failing"] else None
        seen = f"{str(first['observed']).replace('|', '/')} (`{first['scene']}`)" if first else "—"
        lines.append(f"| `{c['name']}`{mark} | {c['expected']} | {count} | {seen} |")
    unscored = next((c for c in prov["clauses"] if c["name"] == "nodata_pixels_unscored"), None)
    if prov["affects_aqualens"]:
        answer = (
            "Yes: a clause that AquaLens's science depends on failed (see the table). "
            "Treat this as a science issue."
        )
    elif unscored is None or not unscored["passing"]:
        answer = "Not established: the check that no empty pixel reached scoring was not read."
    else:
        n_pass, n_unread = len(unscored["passing"]), len(unscored.get("unread") or [])
        lakes = len(unscored.get("examined_lakes") or [])
        exercised = (
            f" {lakes} of those lake windows held empty pixels ({unscored['examined']} in total), "
            "and none reached scoring."
            if lakes
            else " None of those lake windows held an empty pixel, so this run shows no leak but "
            "did not exercise the masking; the masking is tested on a reference scene with empty "
            "pixels (`test_the_production_conversion_never_scores_an_empty_pixel`)."
        )
        answer = (
            "No. AquaLens applies the offset from each scene's processing baseline and masks empty "
            "pixels (DN 0) itself; no empty pixel reached scoring (`nodata_pixels_unscored`) on "
            f"{n_pass} of {n_pass + n_unread} lakes"
            + (f" ({n_unread} not read)." if n_unread else ".")
            + exercised
        )
    lines += [
        "",
        f"**Are AquaLens's results affected?** {answer}",
        "",
        "Draft report for the data provider (facts only; a person decides whether to send it):",
        "",
    ]
    for name in prov["unknown_breaks"]:
        c = next(x for x in prov["clauses"] if x["name"] == name)
        scenes = ", ".join(f"`{f['scene']}`" for f in c["failing"][:3])
        lines.append(
            f"> - `{name}`: expected {c['expected']}; observed {c['failing'][0]['observed']}"
        )
        lines.append(f">   on {scenes}.")
    lines += [
        "",
        "To record a break as a known condition (for example, reported upstream and waiting), a",
        "person adds it under `provider` in `backend/truth/watch_decisions.json` by merge request,",
        "with the reason and the link. The watch then lists it as known instead of filing again.",
    ]
    return "\n".join(lines) + "\n"


def _api(
    method: str, path: str, data: dict[str, Any] | None = None
) -> Any:  # pragma: no cover - network
    base = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(
        f"{base}{path}",
        data=body,
        method=method,
        headers={"PRIVATE-TOKEN": os.environ["GITLAB_TOKEN"]},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read() or b"null")


def multipart(field_name: str, filename: str, content: bytes, mime: str) -> tuple[bytes, str]:
    """A multipart/form-data body with one file, and its Content-Type header."""
    boundary = "aqualens-" + hashlib.sha256(content).hexdigest()[:24]
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field_name}"; '
        f'filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n'
    ).encode()
    return (
        head + content + f"\r\n--{boundary}--\r\n".encode(),
        f"multipart/form-data; boundary={boundary}",
    )


def picture_markdown(
    site: dict[str, Any], geometry: dict[str, Any]
) -> str | None:  # pragma: no cover - network
    """The site's picture uploaded to the project (so the issue keeps it), or the render URL."""
    image = scene_image(site["item_id"], geometry)
    if image is None:
        return None
    alt = f"{site['site']}, Sentinel-2 true colour, {str(site['acquired'])[:10]}"
    try:
        with urllib.request.urlopen(image.url, timeout=60) as resp:
            jpg = resp.read()
        body, ctype = multipart(
            "file", f"{site['site']}-{str(site['acquired'])[:10]}.jpg", jpg, "image/jpeg"
        )
        base = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
        req = urllib.request.Request(
            f"{base}/projects/{os.environ['CI_PROJECT_ID']}/uploads",
            data=body,
            method="POST",
            headers={"PRIVATE-TOKEN": os.environ["GITLAB_TOKEN"], "Content-Type": ctype},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            url = json.loads(resp.read())["url"]
        return f"![{alt}]({url})"
    except Exception as exc:  # the evidence still stands without a stored copy of the picture
        print(f"picture upload failed for {site['site']}: {exc}", file=sys.stderr)
        return f"![{alt}]({image.url})"


def analyst_consumer(configured: list[dict[str, Any]]) -> int | None:
    """The project's consumer id of Upstream Analyst in an ``aiCatalogConfiguredItems`` result."""
    for node in configured:
        if (node.get("item") or {}).get("name") == ANALYST:
            return int(str(node["id"]).rsplit("/", 1)[-1])
    return None


def start_analyst(pid: str, iid: int, goal: str | None = None) -> str:  # pragma: no cover - network
    """Ask Upstream Analyst (advisory: it only posts a note) to classify a new evidence issue."""
    query = (
        f'query {{ aiCatalogConfiguredItems(projectId: "gid://gitlab/Project/{pid}") '
        "{ nodes { id item { name } } } }"
    )
    base = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    req = urllib.request.Request(
        base.removesuffix("/api/v4") + "/api/graphql",
        data=json.dumps({"query": query}).encode(),
        method="POST",
        headers={"PRIVATE-TOKEN": os.environ["GITLAB_TOKEN"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        nodes = json.loads(resp.read())["data"]["aiCatalogConfiguredItems"]["nodes"]
    consumer = analyst_consumer(nodes)
    if consumer is None:
        return "Upstream Analyst is not enabled in this project"
    session = _api_json(
        "POST",
        "/ai/duo_workflows/workflows",
        {
            "project_id": pid,
            "issue_id": iid,
            "ai_catalog_item_consumer_id": consumer,
            "goal": goal
            or (
                f"Upstream Watch filed evidence issue #{iid}. Classify each failing lake "
                "(provider change, science defect or real water change). Advisory only."
            ),
            "environment": "ambient",
            "start_workflow": True,
        },
    )
    return str(session.get("web_url") or session.get("id"))


def _api_json(method: str, path: str, data: dict[str, Any]) -> Any:  # pragma: no cover - network
    base = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    req = urllib.request.Request(
        f"{base}{path}",
        data=json.dumps(data).encode(),
        method=method,
        headers={"PRIVATE-TOKEN": os.environ["GITLAB_TOKEN"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read() or b"null")


def _paged(path: str) -> list[Any]:
    """Every row of a GitLab list endpoint: ``per_page=100``, next ``page`` until a short page.

    O(rows). ``path`` carries the endpoint and its filters, without paging parameters.
    """
    sep = "&" if "?" in path else "?"
    rows: list[Any] = []
    page = 1
    while True:
        batch = _api("GET", f"{path}{sep}per_page=100&page={page}")
        rows += batch
        if len(batch) < 100:
            return rows
        page += 1


def file_issue(report: dict[str, Any]) -> str:  # pragma: no cover - network
    """Create the evidence issue (with pictures, then Upstream Analyst on it), or add a note to the
    open one with the same fingerprint, unless the same scene was already reported.

    A scene is reported once: if the description or any note of an issue with this fingerprint
    (open or closed) carries the report's scene key, nothing is posted. A new failing scene on an
    open issue is new evidence and gets a "Still failing" note; if only a closed issue matches,
    it gets a new issue. A report with an empty scene key (errors only: nothing fails and there is
    no new baseline) names no scene, so this check is skipped and it is filed exactly as before.
    """
    pid = os.environ["CI_PROJECT_ID"]
    issues = _paged(f"/projects/{pid}/issues?state=all&labels={ISSUE_LABEL}")
    body = issue_body(report)
    same = [i for i in issues if report["fingerprint"] in (i.get("description") or "")]
    if report["scene_key"]:
        for issue in same:
            notes = _paged(f"/projects/{pid}/issues/{issue['iid']}/notes")
            texts = [issue.get("description") or "", *(n.get("body") or "" for n in notes)]
            if already_reported(report["scene_key"], texts):
                if issue.get("state") != "opened":
                    print(
                        f"this scene was reported on #{issue['iid']}, which is closed, and no "
                        "decision is recorded in backend/truth/watch_decisions.json: the go-ahead "
                        "inbox lists it until a person decides"
                    )
                return str(issue["web_url"])
    for issue in same:
        if issue.get("state") == "opened":
            _api(
                "POST",
                f"/projects/{pid}/issues/{issue['iid']}/notes",
                {"body": "Still failing.\n\n" + body},
            )
            return str(issue["web_url"])
    geometry = {s.id: s.geometry for s in watched_sites()}
    pictures = {
        s["site"]: md
        for s in picture_sites(report)
        if s["site"] in geometry and (md := picture_markdown(s, geometry[s["site"]]))
    }
    created = _api(
        "POST",
        f"/projects/{pid}/issues",
        {
            "title": ISSUE_TITLE,
            "description": issue_body(report, pictures),
            "labels": f"{ISSUE_LABEL},science",
        },
    )
    try:
        print("Upstream Analyst:", start_analyst(pid, int(created["iid"])))
    except Exception as exc:  # the issue is the signal; a person can still mention the analyst
        print(f"could not start Upstream Analyst: {exc}", file=sys.stderr)
    return str(created["web_url"])


def file_provider_issue(report: dict[str, Any]) -> str:  # pragma: no cover - network
    """Create the data provider evidence issue once per set of failing clauses, then ask Upstream
    Analyst to review it. An issue (open or closed) with the same provider fingerprint means it was
    already filed: nothing is posted again; a closed one stays closed until a person records a
    decision in ``backend/truth/watch_decisions.json``."""
    pid = os.environ["CI_PROJECT_ID"]
    fp = report["provider"]["fingerprint"]
    issues = _paged(f"/projects/{pid}/issues?state=all&labels={PROVIDER_LABEL}")
    same = [i for i in issues if fp and fp in (i.get("description") or "")]
    if same:
        if all(i.get("state") != "opened" for i in same):
            print(
                f"these provider breaks were filed on #{same[0]['iid']}, which is closed, and no "
                "decision is recorded in backend/truth/watch_decisions.json"
            )
        return str(same[0]["web_url"])
    created = _api(
        "POST",
        f"/projects/{pid}/issues",
        {
            "title": PROVIDER_TITLE,
            "description": provider_issue_body(report),
            "labels": f"{PROVIDER_LABEL},science",
        },
    )
    goal = (
        f"Upstream Watch filed data provider evidence issue #{created['iid']}: Planetary Computer "
        "no longer delivers what AquaLens's science assumes. Say whether AquaLens results are "
        "affected (quote the nodata_pixels_unscored and offset clauses) and review the draft "
        "report for the provider: is every statement backed by the evidence in the issue? "
        "Advisory only: post one note, change nothing, send nothing outside GitLab."
    )
    try:
        print("Upstream Analyst:", start_analyst(pid, int(created["iid"]), goal))
    except Exception as exc:  # the issue is the signal; a person can still mention the analyst
        print(f"could not start Upstream Analyst: {exc}", file=sys.stderr)
    return str(created["web_url"])


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - network
    from pystac_client import Client

    parser = argparse.ArgumentParser(prog="python -m app.science.upstream_watch")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--report-dir", type=Path, default=Path("reports/upstream-watch"))
    parser.add_argument("--file-issue", action="store_true")
    args = parser.parse_args(argv)

    client = Client.open(STAC_URL)
    pc._SOURCES.clear()  # provider sources are reused within one run only
    results = [check_site(s, args.days, client) for s in watched_sites()]
    report = build_report(results, recent_baselines(args.days, client))
    args.report_dir.mkdir(parents=True, exist_ok=True)
    report["job_url"] = os.environ.get("CI_JOB_URL")  # where the issues link this report
    (args.report_dir / "report.json").write_text(json.dumps(report, indent=2, default=_np) + "\n")
    (args.report_dir / "issue.md").write_text(issue_body(report))
    (args.report_dir / "provider-issue.md").write_text(provider_issue_body(report))
    print(issue_body(report))
    provider_ok = report["provider"]["healthy"]
    if report["healthy"] and provider_ok:
        return 0
    if args.file_issue:
        # The evidence issue is the signal; a failed job on top of it would repeat it every day.
        if not report["healthy"]:
            print("evidence issue:", file_issue(report))
        if not provider_ok:
            print(provider_issue_body(report))
            print("provider issue:", file_provider_issue(report))
        return 0
    return 1  # unhealthy and nobody was told


def _np(o: Any) -> Any:
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(type(o))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
