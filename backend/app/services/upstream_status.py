"""Today's Upstream Watch result, for /verified.

Upstream Watch runs in the project's daily scheduled pipeline (``app.science.upstream_watch``): the
production science on the newest clear Sentinel-2 scene of each watched lake, with the Earth Truth
physics checks. Its report is a job artifact of a public GitLab project, so this reads it from the
GitLab API without a token: the newest successful scheduled pipeline, its ``upstream-watch`` job,
``report.json``; and the open evidence issue it filed, if any. Cached for an hour; any error gives
``None`` (the page says the check could not be read), never an exception.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

GITLAB_API = os.environ.get("AQUALENS_GITLAB_API", "https://gitlab.com/api/v4")
PROJECT = os.environ.get("AQUALENS_GITLAB_PROJECT", "87574631")
REPORT = "reports/upstream-watch/report.json"
CACHE_S = 3600.0
RETRY_S = 300.0

Fetch = Callable[[str], Any]
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
_now = time.monotonic  # patched in tests


def _get(path: str) -> Any:  # pragma: no cover - network
    with urllib.request.urlopen(f"{GITLAB_API}/{path}", timeout=10) as resp:
        return json.loads(resp.read())


def summarise(
    report: dict[str, Any],
    issue: dict[str, Any] | None,
    job_url: str,
    inbox: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The part of the report /verified shows: one row per lake, and where the evidence is."""
    lakes = []
    for s in report.get("sites", []):
        # A failing check without a measured value or limit cannot be shown as one; leave it out.
        failing = [
            i
            for i in s.get("invariants", [])
            if not i.get("passed") and i.get("value") is not None and i.get("threshold") is not None
        ]
        lakes.append(
            {
                "site": s["site"],
                "acquired": (s.get("acquired") or "")[:10] or None,
                "baseline": s.get("processing_baseline"),
                "level": s.get("level"),
                "skipped": s.get("skipped"),
                "error": s.get("error"),
                "failing": [
                    {
                        "check": i["name"],
                        "value": i["value"],
                        "limit": i["threshold"],
                        # A person recorded it as a known condition of this lake, with this reason.
                        "known": i.get("known"),
                    }
                    for i in failing
                ],
            }
        )
    return {
        "checked_at": report.get("checked_at"),
        "healthy": bool(report.get("healthy")),
        "new_baselines": report.get("new_baselines") or [],
        "lakes": lakes,
        "job_url": job_url,
        "issue": (
            {"iid": issue["iid"], "title": issue["title"], "url": issue["web_url"]}
            if issue
            else None
        ),
        "inbox_url": inbox["web_url"] if inbox else None,
    }


def read(get: Fetch = _get) -> dict[str, Any] | None:
    """The newest Upstream Watch result, or None when GitLab cannot be read."""
    p = f"projects/{PROJECT}"
    try:
        for pipeline in get(f"{p}/pipelines?source=schedule&status=success&per_page=5"):
            job = next(
                (
                    j
                    for j in get(f"{p}/pipelines/{pipeline['id']}/jobs")
                    if j["name"] == "upstream-watch"
                ),
                None,
            )
            if not job:
                continue
            report = get(f"{p}/jobs/{job['id']}/artifacts/{REPORT}")
            labels = urllib.parse.quote("earth-truth")
            open_issues = get(f"{p}/issues?state=opened&labels={labels}&per_page=20")
            issue = next(
                (
                    i
                    for i in open_issues
                    if report.get("fingerprint")
                    and report["fingerprint"] in (i.get("description") or "")
                ),
                None,
            )
            inbox = next(
                iter(get(f"{p}/issues?state=opened&labels=go-ahead-inbox&per_page=1")), None
            )
            return summarise(report, issue, job["web_url"], inbox)
    except Exception:
        return None
    return None


def latest(get: Fetch = _get) -> dict[str, Any] | None:
    """``read`` cached for an hour (five minutes after a failed read). One caller refreshes while
    the others get the last value at once, so a slow GitLab never holds request threads."""
    hit = _cache.get("upstream")
    if hit and hit[0] > _now():
        return hit[1]
    if not _lock.acquire(blocking=False):
        return hit[1] if hit else None
    try:
        value = read(get)
        _cache["upstream"] = (_now() + (CACHE_S if value else RETRY_S), value)
        return value
    finally:
        _lock.release()
