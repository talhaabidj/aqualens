"""Public footprint digest: what an assessment costs, across every receipt this service stored.

Totals cover all assessments. Typical values (median and the 10th–90th percentile spread) use
the most recent ``RECENT`` receipts, so they describe the current build rather than an average
that older, heavier versions would drag up. The recent series is returned oldest first so a
change in cost (e.g. a leaner agent) is visible as a step.

Time complexity O(R) for R = RECENT rows plus one aggregate query; no network I/O.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sqlalchemy import func
from sqlmodel import Session, select

from app.models.footprint import AssessmentFootprint

RECENT = 60


def footprint_digest(db: Session, recent: int = RECENT) -> dict[str, Any] | None:
    """Aggregate stored receipts, or None when no assessment has a receipt yet."""
    count, co2e, energy, water = db.exec(
        select(
            func.count(),
            func.sum(AssessmentFootprint.co2e_g),
            func.sum(AssessmentFootprint.energy_wh),
            func.sum(AssessmentFootprint.water_ml),
        ).select_from(AssessmentFootprint)
    ).one()
    if not count:
        return None

    rows = db.exec(
        select(AssessmentFootprint).order_by(AssessmentFootprint.created_at.desc()).limit(recent)
    ).all()[::-1]
    co2 = np.array([r.co2e_g for r in rows])
    llm_share = np.array([r.receipt["llm_co2e_g"] / r.co2e_g if r.co2e_g else 0.0 for r in rows])
    tokens = [r.receipt["llm_tokens"] for r in rows if r.receipt.get("llm_tokens") is not None]
    latest = rows[-1].receipt

    return {
        "assessments": count,
        "total_co2e_g": float(co2e or 0.0),
        "total_energy_wh": float(energy or 0.0),
        "total_water_ml": float(water or 0.0),
        "window": len(rows),
        "median_co2e_g": float(np.median(co2)),
        "p10_co2e_g": float(np.percentile(co2, 10)),
        "p90_co2e_g": float(np.percentile(co2, 90)),
        "median_energy_wh": float(np.median([r.energy_wh for r in rows])),
        "median_water_ml": float(np.median([r.water_ml for r in rows])),
        "median_llm_tokens": int(np.median(tokens)) if tokens else None,
        "llm_share": float(np.median(llm_share)),
        "region": latest["region"],
        "grid_g_per_kwh": latest["grid_g_per_kwh"],
        "method": latest["method"],
        "method_version": latest["method_version"],
        "recent": [
            {
                "at": r.created_at,
                "co2e_g": r.co2e_g,
                "llm_calls": r.receipt["llm_calls"],
                "llm_tokens": r.receipt.get("llm_tokens"),
            }
            for r in rows
        ],
    }
