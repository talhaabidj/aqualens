"""Measure an assessment run and store its footprint receipt."""

from __future__ import annotations

import logging
import resource
import time
from collections import defaultdict
from dataclasses import dataclass, field

from sqlmodel import Session, select

from app.core.config import get_settings
from app.green.footprint import LlmUsage, Measurement, estimate
from app.models.agent_trace import AgentTrace
from app.models.footprint import AssessmentFootprint
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession

LOGGER = logging.getLogger(__name__)


def _process_cpu_seconds() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_utime + usage.ru_stime


@dataclass(slots=True)
class Meter:
    """CPU and wall time of one run. CPU is process-wide (all threads, incl. GDAL band reads),
    so under concurrent assessments it is an upper bound; the receipt says so."""

    wall_start: float = field(default_factory=time.perf_counter)
    cpu_start: float = field(default_factory=_process_cpu_seconds)

    def elapsed(self) -> tuple[float, float]:
        return _process_cpu_seconds() - self.cpu_start, time.perf_counter() - self.wall_start


def llm_usage(db: Session, sess: MonitoringSession) -> tuple[LlmUsage, ...]:
    """Gemini calls made for this assessment, grouped by model, from the agent trace."""
    risk = db.exec(select(RiskAssessment).where(RiskAssessment.session_id == sess.id)).first()
    if risk is not None and risk.explanation_from is not None:
        return ()  # explanation reused from an identical earlier assessment: no model call
    trace = db.exec(select(AgentTrace).where(AgentTrace.session_id == sess.id)).first()
    if trace is not None and trace.agent_runs:
        by_model: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        for run in trace.agent_runs:
            tin, tout = int(run.get("tokens_in") or 0), int(run.get("tokens_out") or 0)
            calls = int(run.get("llm_calls") or (1 if tin or tout else 0))
            if not calls:
                continue
            model = run.get("model") or trace.gemini_model or "gemini"
            acc = by_model[model]
            acc[0] += calls
            acc[1] += tin
            acc[2] += tout
        return tuple(LlmUsage(m, c, i, o) for m, (c, i, o) in sorted(by_model.items()))
    if risk is not None and str(risk.model_id).startswith("gemini"):
        # Single-call narrative path: one call, token counts not reported by that path.
        return (LlmUsage(str(risk.model_id), 1, None, None),)
    return ()


def record_footprint(
    db: Session, sess: MonitoringSession, meter: Meter, provider_bytes: int = 0
) -> AssessmentFootprint | None:
    """Estimate and upsert the receipt. Never raises: a footprint must not fail an assessment.

    ``provider_bytes`` is what the imagery provider's files cost to read for this run (0 when the
    scene cut came from the cache).
    """
    try:
        cpu_s, wall_s = meter.elapsed()
        measurement = Measurement(
            cpu_seconds=cpu_s,
            wall_seconds=wall_s,
            llm=llm_usage(db, sess),
            provider_bytes=provider_bytes,
        )
        receipt = estimate(measurement, get_settings().aqualens_grid_region, seed_key=str(sess.id))
        row = db.exec(
            select(AssessmentFootprint).where(AssessmentFootprint.session_id == sess.id)
        ).first() or AssessmentFootprint(session_id=sess.id)
        row.co2e_g = receipt.co2e_g.median
        row.energy_wh = receipt.energy_wh.median
        row.water_ml = receipt.water_ml.median
        row.region = receipt.region
        row.method_version = receipt.method_version
        row.receipt = receipt.as_dict()
        db.add(row)
        db.commit()
        return row
    except Exception:
        LOGGER.exception("footprint receipt failed for session %s", sess.id)
        db.rollback()
        return None
