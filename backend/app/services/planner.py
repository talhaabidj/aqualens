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

σ = sqrt(spread² + (DRIFT_PER_DAY · days)²), at least SIGMA_MIN. When the assessment's own 90 %
confidence interval (app.services.confidence) is wider than that spread, its σ (half-width / 1.645)
is used instead; a pixel bootstrap understates the truth, so it only ever widens σ.

Where the satellite saw too little clear water to score ("insufficient" confidence), it has no
answer at all, so a sample there is worth the most a sample can be worth with three bands:
P(other band) = 2/3, the chance a lab lands outside any one band under an uninformed prior.
That holds for water the satellite could not see (cloud, glint), not for an outline drawn on land:
a water body whose latest look was mostly land with too little clear water to score (or no
confidence record) is left out of the plan; a mostly-land outline whose water was scored stays in.

SIGMA_DEFAULT and DRIFT_PER_DAY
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
from app.services.citizen_summary import land_without_water

BANDS = ((-math.inf, 33.0, "low"), (33.0, 66.0, "medium"), (66.0, math.inf, "high"))
THRESHOLDS = ((33.0, "medium"), (66.0, "high"))
HISTORY = 5  # recent assessments used for the spread
# Measured (app.science.planner_calibration): satellite vs lab chlorophyll term at the look, RMS over
# 174 NOAA match-ups before baseline 04.00; drift fitted on 4,262 same-station lab pairs 1-30 days apart.
SIGMA_DEFAULT = 24.2  # score points, when there are fewer than three assessments
SIGMA_MIN = 2.0
DRIFT_PER_DAY = 0.99  # score points of added uncertainty per day since the satellite look
DRINKING_WATER_WEIGHT = 2.0  # a wrong band at a drinking-water source costs twice as much (policy)


@dataclass(frozen=True, slots=True)
class Priority:
    water_body_id: str
    water_body: str
    drinking_water_source: bool
    session_id: str
    score: float | None  # None when the satellite saw too little clear water to score
    level: str
    days_since_look: int
    sigma: float
    p_other_band: float
    weight: float
    priority: float
    reason: str


def _unscored(sess: MonitoringSession) -> bool:
    return (sess.quality or {}).get("level") == "insufficient"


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


Z90 = 1.645  # a two-sided 90 % interval spans ±1.645 σ
P_NO_ANSWER = 2 / 3


def sigma_for(
    scores: list[float], days: int, ci_points: tuple[float, float] | None = None
) -> float:
    spread = float(_std(scores)) if len(scores) >= 3 else SIGMA_DEFAULT
    if ci_points is not None:
        spread = max(spread, (ci_points[1] - ci_points[0]) / (2 * Z90))
    return max(SIGMA_MIN, math.sqrt(spread**2 + (DRIFT_PER_DAY * days) ** 2))


def _ci_points(sess: MonitoringSession, risk: RiskAssessment) -> tuple[float, float] | None:
    """The assessment's 90 % interval in score points, field-evidence bonus included."""
    ci = (sess.quality or {}).get("hazard_ci")
    if not ci:
        return None
    bonus = float((risk.contributors or {}).get("__evidence_bonus", 0.0))
    return (min(1.0, ci[0] + bonus) * 100.0, min(1.0, ci[1] + bonus) * 100.0)


def _std(values: list[float]) -> float:
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))


def _look(days: int) -> str:
    if days == 0:
        return "seen by satellite today"
    return f"last satellite look {days} day{'s' * (days != 1)} ago"


def no_answer_reason(days: int, drinking_water: bool = False) -> str:
    """Why a water body the satellite could not score ranks where it does."""
    source = f"; drinking-water source, weight {DRINKING_WATER_WEIGHT:g}" if drinking_water else ""
    return (
        "The satellite saw too little clear water to score, so a sample is the only answer; "
        f"{_look(days)}{source}."
    )


def reason(score: float, days: int, drinking_water: bool = False) -> str:
    """Why this water body ranks where it does, in one sentence."""
    edge, name = min(THRESHOLDS, key=lambda t: abs(score - t[0]))
    where = "below" if score < edge else "above"
    look = _look(days)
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
    owner_hash: str | None = None,
) -> dict[str, Any]:
    weights = weights or {}
    now = now or datetime.now(UTC)
    statement = (
        select(MonitoringSession, RiskAssessment, WaterBody)
        .join(RiskAssessment, RiskAssessment.session_id == MonitoringSession.id)
        .join(WaterBody, WaterBody.id == MonitoringSession.water_body_id)
        .where(MonitoringSession.status == SessionStatus.COMPLETE)
    )
    if owner_hash is not None:
        statement = statement.where(MonitoringSession.owner_key_hash == owner_hash)
    rows = db.exec(statement.order_by(MonitoringSession.created_at.desc())).all()
    by_body: dict[UUID, list[tuple[MonitoringSession, RiskAssessment, WaterBody]]] = {}
    for row in rows:
        by_body.setdefault(row[0].water_body_id, []).append(row)

    out: list[Priority] = []
    for wb_id, history in by_body.items():
        sess, risk, wb = history[0]
        if land_without_water(sess.aoi_type, sess.quality):
            continue  # no water to sample
        seen = sess.scene_capture_date or sess.created_at
        seen = seen if seen.tzinfo else seen.replace(tzinfo=UTC)
        days = max(0, (now - seen).days)
        no_answer = _unscored(sess)
        score = None if no_answer else round(risk.score * 100.0, 1)
        # The spread comes from scored looks only; an unscored look has no score to compare.
        scored = [r.score * 100.0 for s, r, _ in history[:HISTORY] if not _unscored(s)]
        sigma = sigma_for(scored, days, None if no_answer else _ci_points(sess, risk))
        p = P_NO_ANSWER if no_answer or score is None else p_other_band(score, sigma)
        default = DRINKING_WATER_WEIGHT if wb.drinking_water_source else 1.0
        weight = float(weights.get(wb_id, default))
        why = (
            no_answer_reason(days, wb.drinking_water_source)
            if score is None
            else reason(score, days, wb.drinking_water_source)
        )
        out.append(
            Priority(
                str(wb_id),
                wb.name,
                wb.drinking_water_source,
                str(sess.id),
                score,
                "insufficient" if no_answer else risk.level.value,
                days,
                round(sigma, 1),
                round(p, 3),
                weight,
                round(p * weight, 3),
                why,
            )
        )
    out.sort(key=lambda p: (-p.priority, -(p.score if p.score is not None else 0.0)))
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
                "the score: 24.2 points at the satellite look (174 match-ups), plus 0.99 per day "
                "(4,262 lab pairs). Other parts of the score are assumed to vary no more."
            ),
            "note": "Spread of recent scores when there are three or more, else the calibrated value, plus drift since the last satellite look.",
        },
    }
