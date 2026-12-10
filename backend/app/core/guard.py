"""Protection for a public deployment: an operator key and per-client rate limits.

- ``require_operator``: deleting or editing shared records (water bodies, the drinking-water flag)
  needs ``Authorization: Bearer <AQUALENS_ADMIN_TOKEN>``. Without a configured key (local
  development) the check is off.
- ``require_configured_operator``: issuing and revoking API keys fails closed: without a
  configured operator key it answers 503, because a key lifts the anonymous rate limits.
- ``limit_live_reads``: a 12-month view that is not cached reads a year of satellite imagery, so an
  anonymous client may start ``AQUALENS_LIVE_READS_PER_IP_PER_HOUR`` such reads per hour and all
  clients together ``AQUALENS_LIVE_READS_PER_HOUR``; cached views are free.
- ``limit_creations``: an anonymous client may add ``AQUALENS_WATER_BODIES_PER_IP_PER_HOUR`` water
  bodies per hour (each is a public record); an organisation key is not limited here.
- ``limit_assessments``: each new assessment costs satellite reads and model calls, so an anonymous
  client may start ``AQUALENS_ASSESSMENTS_PER_IP_PER_HOUR`` per hour and all anonymous clients
  together ``AQUALENS_ASSESSMENTS_PER_HOUR``. An organisation that sends its API key
  (``X-API-Key``, app.services.api_keys) has its own hourly quota instead, outside both anonymous
  limits; an unknown or revoked key is refused (401), never treated as anonymous. Over a limit:
  429 with Retry-After.

The limiter keeps its windows in memory, per instance: with N instances a client can reach N times
the per-IP limit. That is acceptable for a demo with at most two instances, and stated here.

Time complexity O(1) amortised per request (each timestamp enters and leaves a deque once).
"""

from __future__ import annotations

import hmac
import threading
import time
from collections import deque
from collections.abc import Mapping

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session

from app.core.config import get_settings
from app.core.database import get_session

WINDOW_S = 3600.0


class SlidingWindow:
    """At most ``limit`` events per ``window`` seconds for each key."""

    def __init__(self, window: float = WINDOW_S) -> None:
        self.window = window
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, now: float | None = None) -> float:
        """Record an event; return 0 if allowed, else seconds until the oldest event expires."""
        if limit <= 0:
            return 0.0
        now = time.monotonic() if now is None else now
        with self._lock:
            events = self._events.setdefault(key, deque())
            while events and now - events[0] >= self.window:
                events.popleft()
            if len(events) >= limit:
                return self.window - (now - events[0])
            events.append(now)
            return 0.0

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


ASSESSMENTS = SlidingWindow()
LIVE_READS = SlidingWindow()
CREATIONS = SlidingWindow()


def client_address(request: Request, trusted_hops: int, header: str | None = None) -> str:
    """The caller's address: the ``header`` an edge proxy sets (for example Cloudflare's
    CF-Connecting-IP), else ``trusted_hops`` entries from the right of X-Forwarded-For.

    Proxies append, so entries to the left of the trusted ones can be forged by the client. A
    named header is used only where the edge in front of the API overwrites it (Cloudflare does);
    behind a chain of proxies that changes per request, X-Forwarded-For's right-hand entries are
    proxy addresses, not the client.
    """
    if header:
        value = request.headers.get(header, "").strip()
        if value:
            return value
    if trusted_hops > 0:
        forwarded = [
            p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()
        ]
        if len(forwarded) >= trusted_hops:
            return forwarded[-trusted_hops]
    return request.client.host if request.client else "unknown"


def check_public_deployment(token: str | None, environ: Mapping[str, str]) -> None:
    """Refuse to start a public deployment that has no operator key.

    Without a key, editing and deleting shared records is open to anyone (meant for local
    development). Cloud Run sets ``K_SERVICE``; there a missing key is a configuration error, so
    the revision fails to start and the previous one keeps serving, instead of running open.
    """
    if environ.get("K_SERVICE") and not token:
        raise RuntimeError(
            "AQUALENS_ADMIN_TOKEN is not set on a public deployment (K_SERVICE is set): refusing "
            "to start with shared records open to anyone."
        )


def require_operator(request: Request) -> None:
    token = get_settings().aqualens_admin_token
    if not token:
        return
    scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(supplied.strip(), token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            # One guard covers editing shared records, lab samples and API keys: name them all.
            detail=(
                "Only the operator of this deployment can do this: edit or delete shared water "
                "bodies, add lab samples, or manage API keys."
            ),
        )


def trusted_submitter(request: Request, db: Session) -> bool:
    """Whether field evidence from this request may change a public score straight away.

    True with the operator key or a valid organisation API key, and on a deployment with no
    operator key (local or private, where everything is open, as in ``require_operator``).
    """
    token = get_settings().aqualens_admin_token
    if not token:
        return True
    scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and hmac.compare_digest(supplied.strip(), token):
        return True
    api_key = request.headers.get("x-api-key", "").strip()
    if api_key:
        from app.services import api_keys

        return api_keys.verify(db, api_key) is not None
    return False


def requester(request: Request, db: Session) -> str | None:
    """Who is asking: "operator" (the operator key), "organisation" (a valid API key) or None.

    Unlike ``trusted_submitter`` this never answers for an open local deployment: it names a
    requester only from what the request carries.
    """
    token = get_settings().aqualens_admin_token
    scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
    if token and scheme.lower() == "bearer" and hmac.compare_digest(supplied.strip(), token):
        return "operator"
    api_key = request.headers.get("x-api-key", "").strip()
    if api_key:
        from app.services import api_keys

        if api_keys.verify(db, api_key) is not None:
            return "organisation"
    return None


def require_configured_operator(request: Request) -> None:
    """Like ``require_operator``, but refuses when no operator key is configured."""
    if not get_settings().aqualens_admin_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API keys are disabled: this deployment has no operator key (AQUALENS_ADMIN_TOKEN).",
        )
    require_operator(request)


def limit_live_reads(request: Request) -> None:
    """Rate-limit work that reads live imagery for a request (an uncached 12-month view)."""
    settings = get_settings()
    who = client_address(
        request, settings.aqualens_trusted_proxy_hops, settings.aqualens_client_ip_header
    )
    wait = LIVE_READS.hit(f"ip:{who}", settings.aqualens_live_reads_per_ip_per_hour)
    if wait:
        _too_many(wait, "You have asked for the maximum number of new 12-month views this hour.")
    wait = LIVE_READS.hit("all", settings.aqualens_live_reads_per_hour)
    if wait:
        _too_many(wait, "This deployment has reached its hourly limit of new 12-month views.")


def limit_assessments(request: Request, db: Session = Depends(get_session)) -> None:
    settings = get_settings()
    supplied = request.headers.get("x-api-key", "").strip()
    if supplied:
        from app.services import api_keys

        key = api_keys.verify(db, supplied)
        if key is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unknown or revoked API key.",
                headers={"WWW-Authenticate": "X-API-Key"},
            )
        wait = ASSESSMENTS.hit(f"key:{key.id}", key.assessments_per_hour)
        if wait:
            _too_many(wait, f"{key.organisation} has used its hourly assessment quota.")
        return
    who = client_address(
        request, settings.aqualens_trusted_proxy_hops, settings.aqualens_client_ip_header
    )
    wait = ASSESSMENTS.hit(f"ip:{who}", settings.aqualens_assessments_per_ip_per_hour)
    if wait:
        _too_many(wait, "You have started the maximum number of assessments for this hour.")
    wait = ASSESSMENTS.hit("all", settings.aqualens_assessments_per_hour)
    if wait:
        _too_many(wait, "This demo has reached its hourly assessment limit.")


def limit_creations(request: Request, db: Session = Depends(get_session)) -> None:
    """Rate-limit new water bodies: each is a public record anyone can see in the lists.

    An organisation's API key is not limited here (its assessments are); an unknown key is refused.
    """
    supplied = request.headers.get("x-api-key", "").strip()
    if supplied:
        from app.services import api_keys

        if api_keys.verify(db, supplied) is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unknown or revoked API key.",
                headers={"WWW-Authenticate": "X-API-Key"},
            )
        return
    settings = get_settings()
    who = client_address(
        request, settings.aqualens_trusted_proxy_hops, settings.aqualens_client_ip_header
    )
    wait = CREATIONS.hit(f"ip:{who}", settings.aqualens_water_bodies_per_ip_per_hour)
    if wait:
        _too_many(wait, "You have added the maximum number of water bodies for this hour.")


def _too_many(wait: float, message: str) -> None:
    minutes = max(1, round(wait / 60))
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"{message} Try again in about {minutes} minute{'s' * (minutes != 1)}.",
        headers={"Retry-After": str(int(wait) + 1)},
    )
