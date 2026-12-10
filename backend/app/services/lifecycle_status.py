"""The newest lifecycle report, for /verified/lifecycle.

``ci/lifecycle_report.py`` runs in the project's daily scheduled pipeline and writes one document
about how the service is looked after (every lifecycle stage's last run, the inbox, the incidents,
the pipelines' footprint), from GitLab's own records. It is a job artifact of a public project, so
this reads it without a token: the newest successful pipeline on the default branch whose jobs
include ``lifecycle-report``, then ``reports/lifecycle/lifecycle.json``. Cached for an hour; five
minutes after a failed read; any error gives ``None`` (the page says the report has not been built
yet), never an exception.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from collections.abc import Callable
from typing import Any

GITLAB_API = os.environ.get("AQUALENS_GITLAB_API", "https://gitlab.com/api/v4")
PROJECT = os.environ.get("AQUALENS_GITLAB_PROJECT", "87574631")
BRANCH = os.environ.get("AQUALENS_GITLAB_BRANCH", "main")
JOB = "lifecycle-report"
REPORT = "reports/lifecycle/lifecycle.json"
# A document missing any of these is not a lifecycle report: a failed read, retried in RETRY_S.
REQUIRED = frozenset(
    {"generated_at", "main", "production", "stages", "inbox", "incidents", "pipelines_footprint"}
)
PIPELINES = 20
CACHE_S = 3600.0
RETRY_S = 300.0

Fetch = Callable[[str], Any]
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
_now = time.monotonic  # patched in tests


def _get(path: str) -> Any:  # pragma: no cover - network
    with urllib.request.urlopen(f"{GITLAB_API}/{path}", timeout=10) as resp:
        return json.loads(resp.read())


def read(get: Fetch = _get) -> dict[str, Any] | None:
    """The newest lifecycle document, with the job it came from, or None."""
    p = f"projects/{PROJECT}"
    try:
        pipelines = get(f"{p}/pipelines?ref={BRANCH}&status=success&per_page={PIPELINES}")
        for pipeline in pipelines:
            job = next(
                (
                    j
                    for j in get(f"{p}/pipelines/{pipeline['id']}/jobs?per_page=100")
                    if j["name"] == JOB and j.get("status") == "success"
                ),
                None,
            )
            if not job:
                continue
            doc = get(f"{p}/jobs/{job['id']}/artifacts/{REPORT}")
            if not isinstance(doc, dict) or not doc.keys() >= REQUIRED:
                return None
            return {**doc, "job_url": job.get("web_url")}
    except Exception:
        return None
    return None


def latest(get: Fetch = _get) -> dict[str, Any] | None:
    """``read`` cached for an hour (five minutes after a failed read). One caller refreshes while
    the others get the last value at once, so a slow GitLab never holds request threads.
    """
    hit = _cache.get("lifecycle")
    if hit and hit[0] > _now():
        return hit[1]
    if not _lock.acquire(blocking=False):
        return hit[1] if hit else None
    try:
        value = read(get)
        _cache["lifecycle"] = (_now() + (CACHE_S if value else RETRY_S), value)
        return value
    finally:
        _lock.release()
