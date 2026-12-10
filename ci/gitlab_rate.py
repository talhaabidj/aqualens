"""GitLab's rate limits, read from its response headers, for the CI scripts that read the API.

GitLab answers 429 with ``Retry-After`` (seconds) and ``RateLimit-Reset`` (Unix time), and every
answer with ``RateLimit-Remaining``. The scripts that read hundreds of objects share one token with
the other jobs of the pipeline, so they wait as long as GitLab asks instead of a fixed back-off,
and slow down before the limit is reached.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping

MAX_WAIT = 120.0  # never wait longer than this for one answer
LOW = 25  # requests left in the window at which a reader pauses until the window resets
RATE_LIMITED_ATTEMPTS = 8  # a 429 is retried this many times in all, each after GitLab's wait


def _number(headers: Mapping[str, str], name: str) -> float | None:
    value = headers.get(name)
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def retry_after(headers: Mapping[str, str], attempt: int, now: float | None = None) -> float:
    """Seconds to wait before trying a 429 again: GitLab's ``Retry-After``, else the time to
    ``RateLimit-Reset``, else ``2 ** attempt``; at most ``MAX_WAIT``."""
    wait = _number(headers, "Retry-After")
    if wait is None:
        reset = _number(headers, "RateLimit-Reset")
        if reset is not None:
            wait = reset - (time.time() if now is None else now)
    if wait is None or wait <= 0:
        wait = float(2**attempt)
    return min(wait, MAX_WAIT)


def pace(
    headers: Mapping[str, str],
    sleep: Callable[[float], None] = time.sleep,
    now: float | None = None,
) -> None:
    """After a successful answer: when fewer than ``LOW`` requests are left in GitLab's window,
    wait until it resets (at most ``MAX_WAIT``)."""
    remaining = _number(headers, "RateLimit-Remaining")
    reset = _number(headers, "RateLimit-Reset")
    if remaining is None or reset is None or remaining >= LOW:
        return
    wait = reset - (time.time() if now is None else now)
    if wait > 0:
        sleep(min(wait, MAX_WAIT))
