"""A daily Gemini budget for public runs, so visitors can always try AquaLens.

The free Gemini quota is small and shared by every run. Assessments started without the operator
key or an organisation API key may use ``AQUALENS_GEMINI_CALLS_PER_DAY`` calls a day (UTC), counted
from the footprint receipts every finished run stores (so the count survives restarts and is the
same on every instance). Past the budget an anonymous run still reads the satellite image and is
scored, with confidence, exactly as before; only the written explanation is the standard one, and
no model call is made. Runs by the operator or an organisation key are not limited here (Gemini's
own quota still applies, and its errors already fall back to the standard explanation).

A run is allowed while today's calls plus :data:`CALLS_PER_RUN` (the most an agent run has used:
4-8 measured, 4.7 on average) stay within the budget. Runs that are still going are not counted
yet, so with C concurrent runs the budget can be passed by at most C x CALLS_PER_RUN calls.
O(R) for R runs finished today.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlmodel import Session, select

from app.core.config import get_settings
from app.models.footprint import AssessmentFootprint

CALLS_PER_RUN = 8
"""Most Gemini calls one agent run has made (measured: 4 to 8, average 4.7)."""

REQUESTERS = ("operator", "organisation")


def _day_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def calls_today(db: Session, now: datetime | None = None) -> int:
    """Gemini calls made by runs that finished since midnight UTC."""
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
        "resets_at": (_day_start(now) + timedelta(days=1)).isoformat(),
    }
