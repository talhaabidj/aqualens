"""Science health of the running service: how well the satellite saw the water lately.

Every completed assessment carries a confidence level (``app.services.confidence``): high, medium,
low, or *insufficient* when too little clear water was seen to score at all. A sudden rise in
insufficient looks is the production symptom of a provider or science problem (a processing
baseline that breaks the water mask, a cloud mask that eats every lake), so the daily production
check (deploy/gcp/verify.sh) fails on it.

``summary`` compares the last ``days`` with the ``days`` before. ``degraded`` means at least
``MIN_LOOKS`` recent assessments, at least half of them insufficient, and a share that rose by 20
points or more on the window before (or no comparable window). O(assessments in both windows).
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlmodel import Session, select

from app.models.session import MonitoringSession, SessionStatus

MIN_LOOKS = 10
DEGRADED_SHARE = 0.5
RISE = 0.2


def _window(qualities: list[dict[str, Any] | None]) -> dict[str, Any]:
    levels = Counter(str((q or {}).get("level") or "unknown") for q in qualities)
    n = sum(levels.values())
    return {
        "n": n,
        "by_level": dict(sorted(levels.items())),
        "insufficient_share": round(levels["insufficient"] / n, 3) if n else None,
    }


def summary(db: Session, days: int = 7, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    start = now - timedelta(days=2 * days)
    # Only the two columns used: the endpoint is public.
    rows = db.exec(
        select(MonitoringSession.created_at, MonitoringSession.quality).where(
            MonitoringSession.status == SessionStatus.COMPLETE,
            MonitoringSession.created_at >= start,
        )
    ).all()

    def created(at: datetime) -> datetime:
        return at if at.tzinfo else at.replace(tzinfo=UTC)

    cut = now - timedelta(days=days)
    recent = _window([quality for at, quality in rows if created(at) >= cut])
    previous = _window([quality for at, quality in rows if created(at) < cut])
    if recent["n"] < MIN_LOOKS:
        status = "too_few"
    else:
        share, before = recent["insufficient_share"], previous["insufficient_share"]
        comparable = previous["n"] >= MIN_LOOKS and before is not None
        rose = not comparable or share - before >= RISE
        status = "degraded" if share >= DEGRADED_SHARE and rose else "ok"
    return {"window_days": days, "recent": recent, "previous": previous, "status": status}
