"""Upstream Watch: is the real world still compatible with AquaLens's science?

Run on a schedule (monitor stage). For each watched site it takes the newest
Sentinel-2 L2A scene, runs the *production* science on it and checks the same
physics invariants as Earth Truth. It also records every ESA processing
baseline seen in the catalog, because a new baseline is exactly the kind of
upstream change that silently broke AquaLens in 2022.

When something fails it files (or updates) ONE GitLab issue labelled
``earth-truth`` containing evidence only: numbers, scene ids, baselines, links.
It does not diagnose and does not start an agent; a person decides whether to
assign the issue to the Science Triage flow (Assisted autonomy).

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
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from app.science import invariants as inv
from app.science.golden import STAC_URL, Site, load_sites
from app.services.satellite.base import NoClearViewError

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


def check_site(site: Site, days: int, client: Any) -> LiveResult:  # pragma: no cover - network
    import planetary_computer

    from app.science.fetch import fetch_cut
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
    try:
        found = first_clear(
            [planetary_computer.sign(i) for i in items],
            lambda item: bandstack_from_cut(fetch_cut(item, site.geometry)),
        )
    except Exception as exc:
        return LiveResult(site.id, None, None, None, error=f"{type(exc).__name__}: {exc}")
    if found is None:
        return LiveResult(
            site.id, None, None, None,
            skipped=f"cloud over the lake in all {len(items)} recent scenes ({window})",
        )  # fmt: skip
    item, stack = found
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


def build_report(results: list[LiveResult], baselines: dict[str, int]) -> dict[str, Any]:
    new = sorted(b for b in baselines if b not in KNOWN_BASELINES)
    failing = [r for r in results if r.failing]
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
                "invariants": [i.as_dict() for i in r.invariants],
            }
            for r in results
        ],
        "baselines_seen": baselines,
        "new_baselines": new,
        "healthy": not failing and not new and not errors,
        "fingerprint": fingerprint(results, new),
    }


def fingerprint(results: list[LiveResult], new_baselines: list[str]) -> str:
    """Stable id of *what* is failing (not the values), to avoid duplicate issues."""
    keys = sorted(f"{r.site}:{i.name}" for r in results for i in r.failing) + [
        f"baseline:{b}" for b in new_baselines
    ]
    return hashlib.sha256("|".join(keys).encode()).hexdigest()[:12]


def issue_body(report: dict[str, Any]) -> str:
    lines = [
        "Upstream Watch ran the **production** AquaLens science on the newest Sentinel-2 scene of each watched",
        "site and checked the Earth Truth physics invariants. This issue contains evidence only; it does not",
        "diagnose. Assign it to the Science Triage flow if you want an analysis.",
        "",
        f"Checked at: `{report['checked_at']}` · fingerprint: `{report['fingerprint']}`",
        "",
        "| Site | Scene | Acquired | Baseline | Score | Level | Failing invariants (value / limit) |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in report["sites"]:
        bad = [i for i in s["invariants"] if not i["passed"]]
        skipped = f"skipped: {s['skipped']}" if s.get("skipped") else None
        cell = "; ".join(f"`{i['name']}` {i['value']:.3f} / {i['threshold']:.3f}" for i in bad) or (
            s["error"] or skipped or "—"
        )
        lines.append(
            f"| {s['site']} | `{s['item_id']}` | {str(s['acquired'])[:10]} | {s['processing_baseline']} | "
            f"{s['score']} | {s['level']} | {cell} |"
        )
    lines += [
        "",
        f"Processing baselines seen in the last window: `{json.dumps(report['baselines_seen'], sort_keys=True)}`",
    ]
    if report["new_baselines"]:
        lines.append(
            f"**New baselines never checked by Earth Truth:** {', '.join(report['new_baselines'])}"
        )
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


def file_issue(report: dict[str, Any]) -> str:  # pragma: no cover - network
    """Create the evidence issue, or add a note to the open one with the same fingerprint."""
    pid = os.environ["CI_PROJECT_ID"]
    open_issues = _api(
        "GET", f"/projects/{pid}/issues?state=opened&labels={ISSUE_LABEL}&per_page=50"
    )
    body = issue_body(report)
    for issue in open_issues:
        if report["fingerprint"] in (issue.get("description") or ""):
            _api(
                "POST",
                f"/projects/{pid}/issues/{issue['iid']}/notes",
                {"body": "Still failing.\n\n" + body},
            )
            return str(issue["web_url"])
    created = _api(
        "POST",
        f"/projects/{pid}/issues",
        {"title": ISSUE_TITLE, "description": body, "labels": f"{ISSUE_LABEL},science"},
    )
    return str(created["web_url"])


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - network
    from pystac_client import Client

    parser = argparse.ArgumentParser(prog="python -m app.science.upstream_watch")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--report-dir", type=Path, default=Path("reports/upstream-watch"))
    parser.add_argument("--file-issue", action="store_true")
    args = parser.parse_args(argv)

    client = Client.open(STAC_URL)
    results = [check_site(s, args.days, client) for s in watched_sites()]
    report = build_report(results, recent_baselines(args.days, client))
    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "report.json").write_text(json.dumps(report, indent=2, default=_np) + "\n")
    (args.report_dir / "issue.md").write_text(issue_body(report))
    print(issue_body(report))
    if report["healthy"]:
        return 0
    if args.file_issue:
        # The evidence issue is the signal; a failed job on top of it would repeat it every day.
        print("evidence issue:", file_issue(report))
        return 0
    return 1  # unhealthy and nobody was told


def _np(o: Any) -> Any:
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(type(o))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
