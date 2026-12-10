"""The newest "since the last release" ledger and agent sessions, from the daily refresh job.

The committed ``backend/ledgers/unreleased.json`` and ``app/green/data/agent_sessions.json`` are
snapshots: the work merged after them is missing until someone rebuilds them. The ``ledger-refresh``
CI job rebuilds both every day from the GitLab API (``ci/approval_ledger.py build --version
unreleased`` and ``python -m app.green.agents collect``) and publishes them as job artifacts of a
public project, so this reads them without a token from the newest successful job on the default
branch. The ledger is used only if it is the unreleased one and its SHA-256 chain is intact (checked
by the caller); anything else, or any error, falls back to the committed files. Cached for an hour,
five minutes after a failed read. A refresh runs in a background thread, so no request waits for
GitLab: until the first read lands, the committed files are served.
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
JOB = "ledger-refresh"
LEDGER = "reports/ledger/unreleased.json"
SESSIONS = "reports/ledger/agent_sessions.json"
CACHE_S = 3600.0
RETRY_S = 300.0

Fetch = Callable[[str], Any]
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
_now = time.monotonic  # patched in tests
_enabled = os.environ.get("AQUALENS_LEDGER_REFRESH", "1") != "0"  # off in tests


def _get(path: str) -> Any:  # pragma: no cover - network
    with urllib.request.urlopen(f"{GITLAB_API}/{path}", timeout=10) as resp:
        return json.loads(resp.read())


def read(get: Fetch = _get) -> dict[str, Any] | None:
    """``{"ledger": ..., "sessions": ...}`` from the newest refresh job, or None."""
    base = f"projects/{PROJECT}/jobs/artifacts/{BRANCH}/raw"
    try:
        ledger = get(f"{base}/{LEDGER}?job={JOB}")
        if not isinstance(ledger, dict) or ledger.get("version") != "unreleased":
            return None
        try:
            sessions = get(f"{base}/{SESSIONS}?job={JOB}")
        except Exception:
            sessions = None
        return {"ledger": ledger, "sessions": sessions if isinstance(sessions, dict) else None}
    except Exception:
        return None


def _refresh(get: Fetch) -> None:
    try:
        value = read(get)
        previous = _cache.get("refresh")
        kept = value or (previous[1] if previous else None)  # a failed read keeps the last good one
        _cache["refresh"] = (_now() + (CACHE_S if value else RETRY_S), kept)
    finally:
        _lock.release()


def _spawn(target: Callable[[], None]) -> None:  # patched in tests to run inline
    threading.Thread(target=target, daemon=True, name="ledger-refresh").start()


def latest(get: Fetch = _get) -> dict[str, Any] | None:
    """The last value read (an hour old at most, five minutes after a failed read). When it is due,
    one caller starts a background refresh and every caller gets the last value at once."""
    if not _enabled:
        return None
    hit = _cache.get("refresh")
    if hit and hit[0] > _now():
        return hit[1]
    if _lock.acquire(blocking=False):  # released by the refresh
        try:
            _spawn(lambda: _refresh(get))
        except Exception:  # no thread: try again on a later request
            _lock.release()
    return hit[1] if hit else None
