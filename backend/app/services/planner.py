"""Sampling-priority planner: where should a field team with a limited lab budget sample first?

For each water body, take its latest score s (0–100) and an uncertainty σ, and estimate the
probability that a lab sample would put it in a different risk band than the satellite did:

    P(other band) = 1 − [Φ((upper − s)/σ) − Φ((lower − s)/σ)]

where [lower, upper) is the band s falls in (low < 33 ≤ medium < 66 ≤ high). That is the value of
information of sampling there: a sample matters most where the satellite answer is most likely to
change. Priority = P × weight. The weight is 1, or DRINKING_WATER_WEIGHT for a water body flagged as a
drinking-water source (a policy choice, stated in the response), unless the caller passes its own.
Ties go to the higher score.

σ combines two sources:

- the spread at the satellite look: the standard deviation of the water body's recent scores, or
  SIGMA_DEFAULT when there are fewer than three;
- drift since the look: conditions change, so σ grows by DRIFT_PER_DAY points per day.

σ = sqrt(spread² + (DRIFT_PER_DAY · days)²), at least SIGMA_MIN. SIGMA_DEFAULT and DRIFT_PER_DAY
are measured against NOAA lab samples from western Lake Erie for the chlorophyll part of the score
(app.science.planner_calibration; tests/test_planner_calibration.py keeps them equal to the fit).
The other parts of the score are assumed to vary no more. The response states all of this.

Time complexity O(W·H) for W water bodies and H recent assessments each; sorting O(W log W).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlmodel import Session, select

from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody

BANDS = ((-math.inf, 33.0, "low"), (33.0, 66.0, "medium"), (66.0, math.inf, "high"))
THRESHOLDS = ((33.0, "medium"), (66.0, "high"))
HISTORY = 5  # recent assessments used for the spread
# Measured (app.science.planner_calibration): satellite vs lab chlorophyll term at the look, RMS over
# 174 NOAA match-ups before baseline 04.00; drift fitted on 4,262 same-station lab pairs 1-30 days apart.
SIGMA_DEFAULT = 8.3  # score points, when there are fewer than three assessments
SIGMA_MIN = 2.0
DRIFT_PER_DAY = 0.34  # score points of added uncertainty per day since the satellite look
DRINKING_WATER_WEIGHT = 2.0  # a wrong band at a drinking-water source costs twice as much (policy)


@dataclass(frozen=True, slots=True)
class Priority:
    water_body_id: str
    water_body: str
    drinking_water_source: bool
    session_id: str
    score: float
    level: str
    days_since_look: int
    sigma: float
    p_other_band: float
    weight: float
    priority: float
    reason: str


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def band(score: float) -> tuple[float, float, str]:
    return next(b for b in BANDS if b[0] <= score < b[1])


def p_other_band(score: float, sigma: float) -> float:
    """Probability that the true score lies outside the band the satellite score is in."""
    lower, upper, _ = band(score)
    below = _phi((lower - score) / sigma)  # 0 for the open-ended low band
    above = 1.0 - _phi((upper - score) / sigma)  # 0 for the open-ended high band
    return min(1.0, below + above)


def sigma_for(scores: list[float], days: int) -> float:
    spread = float(_std(scores)) if len(scores) >= 3 else SIGMA_DEFAULT
    return max(SIGMA_MIN, math.sqrt(spread**2 + (DRIFT_PER_DAY * days) ** 2))


def _std(values: list[float]) -> float:
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))


def reason(score: float, days: int, drinking_water: bool = False) -> str:
    """Why this water body ranks where it does, in one sentence."""
    edge, name = min(THRESHOLDS, key=lambda t: abs(score - t[0]))
    where = "below" if score < edge else "above"
    look = (
        "seen by satellite today"
        if days == 0
        else f"last satellite look {days} day{'s' * (days != 1)} ago"
    )
    gap = round(abs(score - edge))
    points = f"{gap} point{'s' * (gap != 1)}"
    source = f"; drinking-water source, weight {DRINKING_WATER_WEIGHT:g}" if drinking_water else ""
    return f"Score {score:.0f} is {points} {where} the {name}-risk threshold ({edge:.0f}); {look}{source}."


def plan(
    db: Session,
    *,
    weights: dict[UUID, float] | None = None,
    limit: int = 10,
    now: datetime | None = None,
) -> dict[str, Any]:
    weights = weights or {}
    now = now or datetime.now(UTC)
    rows = db.exec(
        select(MonitoringSession, RiskAssessment, WaterBody)
        .join(RiskAssessment, RiskAssessment.session_id == MonitoringSession.id)
        .join(WaterBody, WaterBody.id == MonitoringSession.water_body_id)
        .where(MonitoringSession.status == SessionStatus.COMPLETE)
        .order_by(MonitoringSession.created_at.desc())
    ).all()
    by_body: dict[UUID, list[tuple[MonitoringSession, RiskAssessment, WaterBody]]] = {}
    for row in rows:
        by_body.setdefault(row[0].water_body_id, []).append(row)

    out: list[Priority] = []
    for wb_id, history in by_body.items():
        sess, risk, wb = history[0]
        score = round(risk.score * 100.0, 1)
        seen = sess.scene_capture_date or sess.created_at
        seen = seen if seen.tzinfo else seen.replace(tzinfo=UTC)
        days = max(0, (now - seen).days)
        sigma = sigma_for([r.score * 100.0 for _, r, _ in history[:HISTORY]], days)
        p = p_other_band(score, sigma)
        default = DRINKING_WATER_WEIGHT if wb.drinking_water_source else 1.0
        weight = float(weights.get(wb_id, default))
        out.append(
            Priority(str(wb_id), wb.name, wb.drinking_water_source, str(sess.id), score,
                     risk.level.value, days, round(sigma, 1), round(p, 3), weight,
                     round(p * weight, 3), reason(score, days, wb.drinking_water_source))  # fmt: skip
        )
    out.sort(key=lambda p: (-p.priority, -p.score))
    return {
        "priorities": [asdict(p) for p in out[:limit]],
        "water_bodies_considered": len(out),
        "assumptions": {
            "bands": {"low": "< 33", "medium": "33 to 66", "high": ">= 66"},
            "sigma_default_points": SIGMA_DEFAULT,
            "drift_points_per_day": DRIFT_PER_DAY,
            "history": HISTORY,
            "drinking_water_weight": DRINKING_WATER_WEIGHT,
            "calibration": (
                "Measured against NOAA lab samples (western Lake Erie) for the chlorophyll part of "
                "the score: 8.3 points at the satellite look (174 match-ups), plus 0.34 per day "
                "(4,262 lab pairs). Other parts of the score are assumed to vary no more."
            ),
            "note": "Spread of recent scores when there are three or more, else the calibrated value, plus drift since the last satellite look.",
        },
    }
