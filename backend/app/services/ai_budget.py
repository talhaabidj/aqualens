"""A daily Gemini budget for public runs, so visitors can always try AquaLens.

The free Gemini quota is small and shared by every run. Assessments started without the operator
key or an organisation API key may use ``AQUALENS_GEMINI_CALLS_PER_DAY`` calls a quota day, counted
from the footprint receipts every finished run stores (so the count survives restarts and is the
same on every instance). Past the budget an anonymous run still reads the satellite image and is
scored, with confidence, exactly as before; only the written explanation is the standard one, and
no model call is made. Runs by the operator or an organisation key are not limited here (Gemini's
own quota still applies, and its errors already fall back to the standard explanation).

The day is Google's quota day: requests-per-day limits reset at midnight Pacific time, so the
budget does too (counting UTC days would let two of Google's days share one budget).

A run is allowed while today's calls plus :data:`CALLS_PER_RUN` (the most an agent run has used:
4-8 measured, 4.7 on average) stay within the budget. Runs that are still going are not counted
yet, so with C concurrent runs the budget can be passed by at most C x CALLS_PER_RUN calls.
Cost: O(R) for the R runs finished since the quota day began (one query, then a sum).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from app.core.config import get_settings
from app.models.footprint import AssessmentFootprint

CALLS_PER_RUN = 8
"""Most Gemini calls one agent run has made (measured: 4 to 8, average 4.7)."""

REQUESTERS = ("operator", "organisation")


QUOTA_DAY = ZoneInfo("America/Los_Angeles")
"""Google's daily quotas reset at midnight Pacific time."""


def _day_start(now: datetime | None = None) -> datetime:
    """Midnight Pacific time that began the current quota day, in UTC."""
    local = (now or datetime.now(UTC)).astimezone(QUOTA_DAY)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _next_day_start(now: datetime | None = None) -> datetime:
    """Next midnight Pacific time, in UTC (23 or 25 hours away on a clock-change day)."""
    local = _day_start(now).astimezone(QUOTA_DAY) + timedelta(days=1, hours=2)
    return local.replace(hour=0, minute=0).astimezone(UTC)


def calls_today(db: Session, now: datetime | None = None) -> int:
    """Gemini calls made by runs that finished since the quota day began."""
    rows = db.exec(
        select(AssessmentFootprint.receipt).where(AssessmentFootprint.created_at >= _day_start(now))
    ).all()
    total = 0
    for receipt in rows:
        data = json.loads(receipt) if isinstance(receipt, str) else (receipt or {})
        total += int(data.get("llm_calls") or 0)
    return total


def allows(db: Session, requested_by: str | None, now: datetime | None = None) -> bool:
    """Whether a run may call Gemini today."""
    budget = get_settings().aqualens_gemini_calls_per_day
    if not budget or requested_by in REQUESTERS:
        return True
    return calls_today(db, now) + CALLS_PER_RUN <= budget


def status(db: Session, now: datetime | None = None) -> dict[str, Any]:
    """The public view: whether a new public assessment gets the AI explanation today."""
    budget = get_settings().aqualens_gemini_calls_per_day
    used = calls_today(db, now)
    return {
        "calls_per_day": budget or None,
        "calls_today": used,
        "ai_explanation_available": not budget or used + CALLS_PER_RUN <= budget,
        "resets_at": _next_day_start(now).isoformat(),
    }
