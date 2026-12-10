"""End-to-end monitoring pipeline.

Each step is a function over the database. The :func:`run_full` entry
point is what the API's ``BackgroundTasks`` invokes after creating a
session. Re-running ``run_full`` is idempotent: existing rows for the
session are cleared before new ones are written.
"""

from __future__ import annotations

import math
import socket
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func
from sqlalchemy.orm.exc import ObjectDeletedError, StaleDataError
from sqlmodel import Session, select
from sqlmodel import Session as DBSession

from app.core import telemetry
from app.core.database import get_engine
from app.core.logging import get_logger
from app.green.record import Meter, record_footprint
from app.models.agent_trace import AgentTrace
from app.models.base import utcnow
from app.models.evidence import FieldEvidence
from app.models.risk_assessment import RiskAssessment
from app.models.session import AOIType, MonitoringSession, SessionStatus
from app.models.spectral_index import SpectralIndex
from app.models.water_body import WaterBody
from app.science import version as science_version
from app.services import (
    ai_budget,
    bloom,
    confidence,
    explanation_cache,
    place_names,
    reasoning,
    watchlist,
)
from app.services.citizen_summary import land_without_water
from app.services.indices import IndexAggregate, IndexBundle, compute_all
from app.services.report_generator import (
    persist_report,
    render_report_html,
    render_report_pdf,
)
from app.services.risk_model import RiskScore, score_risk
from app.services.run_liveness import heartbeat
from app.services.satellite.base import (
    BandStack,
    ImageryBundle,
    NoClearViewError,
    SceneNotFoundError,
)
from app.services.satellite.factory import get_satellite_provider
from app.utils.location import centroid_lat_lng, is_placeholder_name
from app.utils.numbers import as_float, finite_or_none

LOGGER = get_logger(__name__)


def _open_session() -> DBSession:
    return Session(get_engine())


def _load_session_and_water_body(
    db: DBSession, session_id: UUID
) -> tuple[MonitoringSession, WaterBody]:
    sess = db.get(MonitoringSession, session_id)
    if sess is None:
        raise LookupError(f"session {session_id} not found")
    wb = db.get(WaterBody, sess.water_body_id)
    if wb is None:
        raise LookupError(f"water body {sess.water_body_id} not found")
    return sess, wb


IMAGERY_STAGE = "Fetching imagery"


def _set_status(
    db: DBSession,
    sess: MonitoringSession,
    status: SessionStatus,
    message: str | None = None,
) -> None:
    sess.status = status
    sess.status_message = message
    sess.updated_at = utcnow()  # the heartbeat of a running assessment (app.services.run_liveness)
    db.add(sess)
    db.commit()


def retrieve_imagery(sess: MonitoringSession, water_body: WaterBody) -> ImageryBundle:
    """Step 2 — fetch a Sentinel-2 scene clipped to the AOI."""
    provider = get_satellite_provider()
    return provider.fetch(
        geometry=water_body.geometry,
        start_date=sess.start_date,
        end_date=sess.end_date,
        max_cloud_cover=sess.max_cloud_cover,
    )


# Thresholds for the AOI water/land classification. Two cuts on the share of
# valid pixels passing the water test (NDWI > 0 and MNDWI > 0). Indices are
# medians over water pixels only, so this says how much of the area was scored:
#   >= 0.50  → primarily water
#   >= 0.20  → mixed water/land
#   <  0.20  → primarily land (a small part of the area is scored, if any)
WATER_FRACTION_WATER_THRESHOLD = 0.50
WATER_FRACTION_MIXED_THRESHOLD = 0.20


def _classify_aoi(water_fraction: float) -> AOIType:
    if water_fraction >= WATER_FRACTION_WATER_THRESHOLD:
        return AOIType.WATER
    if water_fraction >= WATER_FRACTION_MIXED_THRESHOLD:
        return AOIType.MIXED
    return AOIType.LAND


def _store_aoi_classification(
    db: DBSession,
    sess: MonitoringSession,
    water_fraction: float,
    quality: confidence.Confidence | None = None,
) -> None:
    sess.water_fraction = float(water_fraction)
    sess.aoi_type = _classify_aoi(water_fraction)
    if quality is not None:
        sess.quality = quality.as_dict()
    db.add(sess)
    db.commit()


def _store_bloom(
    db: DBSession, sess: MonitoringSession, stack: BandStack, index_bundle: IndexBundle
) -> None:
    """Where the algae is, from the same pixels the score used; never fails the assessment."""
    from app.core.config import get_settings  # local import to keep module light

    try:
        sess.bloom = bloom.compute(
            stack, index_bundle.scored, sess.id, Path(get_settings().upload_dir)
        )
    except Exception:
        LOGGER.exception("Bloom extent for session %s failed", sess.id)
        sess.bloom = None
    db.add(sess)
    db.commit()


def store_imagery_metadata(db: DBSession, sess: MonitoringSession, bundle: ImageryBundle) -> None:
    sess.scene_id = bundle.scene_id
    sess.scene_capture_date = bundle.capture_date
    sess.scene_cloud_cover = bundle.cloud_cover
    sess.scene_provider = bundle.provider
    sess.scene_thumbnail_url = bundle.thumbnail_url
    sess.scene_metadata = bundle.metadata
    db.add(sess)
    db.commit()


def store_indices(
    db: DBSession, sess: MonitoringSession, aggregates: Iterable[IndexAggregate]
) -> list[SpectralIndex]:
    """Step 3 — replace any existing indices for this session and persist."""
    db.exec(delete(SpectralIndex).where(SpectralIndex.session_id == sess.id))
    db.commit()

    rows: list[SpectralIndex] = []
    for agg in aggregates:
        row = SpectralIndex(
            session_id=sess.id,
            name=agg.name,
            value=finite_or_none(agg.value),
            min_value=finite_or_none(agg.min_value),
            max_value=finite_or_none(agg.max_value),
            stddev=finite_or_none(agg.stddev),
            interpretation=agg.interpretation,
            bands=agg.bands,
            sample_count=agg.sample_count,
            extra={
                "mad": agg.mad if math.isfinite(agg.mad) else None,
                "n_effective": agg.n_effective,
            },
        )
        db.add(row)
        rows.append(row)
    db.commit()
    for row in rows:
        db.refresh(row)
    return rows


def _existing_evidence(db: DBSession, sess: MonitoringSession) -> list[FieldEvidence]:
    """The verified observations, newest first: only these change the score and the narrative."""
    return list(
        db.exec(
            select(FieldEvidence)
            .where(FieldEvidence.session_id == sess.id, FieldEvidence.verified.is_(True))
            .order_by(FieldEvidence.created_at.desc())
        ).all()
    )


def upsert_risk_assessment(
    db: DBSession,
    sess: MonitoringSession,
    water_body: WaterBody,
    indices: list[SpectralIndex],
    score: RiskScore,
    bundle: reasoning.ReasoningBundle,
    model_id: str,
    *,
    agent_trace_id: UUID | None = None,
    reporter_summary: dict | None = None,
    replace_reporter_summary: bool = False,
    explanation_key: str | None = None,
    explanation_from: UUID | None = None,
) -> RiskAssessment:
    existing = db.exec(
        select(RiskAssessment).where(RiskAssessment.session_id == sess.id)
    ).one_or_none()
    if existing is None:
        existing = RiskAssessment(
            session_id=sess.id,
            score=score.score,
            level=score.level,
            urgency=score.urgency,
            recommendation=bundle.recommendation,
            reasoning=bundle.reasoning,
            limitations=bundle.limitations,
            contributors=score.contributors,
            model_id=model_id,
            agent_trace_id=agent_trace_id,
            field_brief=reporter_summary,
            science_version=science_version.SCIENCE_VERSION,
            explanation_key=explanation_key,
            explanation_from=explanation_from,
        )
        db.add(existing)
    else:
        existing.score = score.score
        existing.level = score.level
        existing.urgency = score.urgency
        existing.recommendation = bundle.recommendation
        existing.reasoning = bundle.reasoning
        existing.limitations = bundle.limitations
        existing.contributors = score.contributors
        existing.model_id = model_id
        existing.science_version = science_version.SCIENCE_VERSION
        # Only overwrite agent metadata when the new run produced one;
        # this lets a fallback to the deterministic narrator preserve
        # the previous trace rather than nulling it out.
        if agent_trace_id is not None:
            existing.agent_trace_id = agent_trace_id
        if replace_reporter_summary or reporter_summary is not None:
            existing.field_brief = reporter_summary
        existing.explanation_key = explanation_key
        existing.explanation_from = explanation_from
        if explanation_from is not None:
            # The narrative now comes from another assessment; this session's own trace (if a
            # previous run left one) no longer describes it.
            existing.agent_trace_id = None
    db.commit()
    db.refresh(existing)
    return existing


def generate_and_store_report(
    db: DBSession,
    sess: MonitoringSession,
    water_body: WaterBody,
    indices: list[SpectralIndex],
    evidence: list[FieldEvidence],
    risk: RiskAssessment,
) -> None:
    html = render_report_html(
        session=sess,
        water_body=water_body,
        indices=indices,
        evidence=evidence,
        risk=risk,
    )
    pdf_bytes = render_report_pdf(html)
    persist_report(db, session=sess, pdf_bytes=pdf_bytes)


DETERMINISTIC_NARRATOR = "deterministic-narrator"
BUDGET_NARRATOR = "deterministic-budget"
"""Model id of an explanation written without Gemini because the day's public budget was used."""


def _single_call_narrative(
    sess: MonitoringSession,
    water_body: WaterBody,
    aggregates: list[IndexAggregate],
    evidence: list[FieldEvidence],
    score: RiskScore,
) -> tuple[reasoning.ReasoningBundle, bool]:
    """One Gemini narrative, or the deterministic narrator when Gemini is unavailable.

    The main key, then any fallback keys (``GOOGLE_API_KEY_FALLBACKS``). When all are out of
    quota or Gemini keeps failing, the assessment still completes with the deterministic narrative (the score never depends on the
    model). A missing key is a configuration error and is not hidden.
    Returns (bundle, written_by_model).
    """
    aoi_type = sess.aoi_type.value if sess.aoi_type else None
    try:
        bundle = reasoning.generate_reasoning(
            score=score,
            indices=aggregates,
            evidence=evidence,
            water_body=water_body,
            water_fraction=sess.water_fraction,
            aoi_type=aoi_type,
        )
        return bundle, True
    except reasoning.ConfigurationError:
        raise
    except Exception as exc:
        LOGGER.warning(
            "Gemini narrative unavailable for session %s (%s); using the deterministic narrator",
            sess.id,
            exc,
        )
        return reasoning.deterministic_bundle(score, aggregates, aoi_type=aoi_type), False


def score_and_explain(
    db: DBSession,
    sess: MonitoringSession,
    water_body: WaterBody,
    indices: list[SpectralIndex],
    *,
    trusted: bool = False,
) -> RiskAssessment:
    """Steps 4–6: compute the numeric score, get an LLM narrative, persist.

    ``trusted``: the run was started by the operator or an organisation (a re-score after
    verified evidence always is), so the daily public Gemini budget does not apply.
    """

    evidence = _existing_evidence(db, sess)

    aggregates = [
        IndexAggregate(
            name=row.name,
            value=as_float(row.value),
            min_value=row.min_value or 0.0,
            max_value=row.max_value or 0.0,
            stddev=row.stddev or 0.0,
            sample_count=row.sample_count or 0,
            interpretation=row.interpretation or "",
            bands=row.bands,
        )
        for row in indices
    ]

    score = score_risk(aggregates, evidence)

    from app.core.config import get_settings  # local import to keep module light

    settings = get_settings()
    agent_trace_id: UUID | None = None
    reporter_summary_payload: dict | None = None
    by_model = True  # False when the deterministic narrator stood in for Gemini

    # Agentic path: orchestrator runs all four sub-agents, persists the
    # trace, and returns the narrative + Reporter summary. Single-call
    # ``generate_reasoning`` remains the fallback for ``AQUALENS_FAKE_GEMINI``
    # mode and when the agentic flag is off.
    #
    # Too little clear water to score, or a mostly-land outline with no confidence record:
    # nothing for the agents to explain, and the deterministic summary already says so;
    # burning Gemini tokens on it would be wasted. Otherwise the agents run whatever the
    # outline's land share: only its water, away from the shore, is scored.
    insufficient = (sess.quality or {}).get("level") == "insufficient"
    has_clear_water = not insufficient and not land_without_water(sess.aoi_type, sess.quality)
    use_agentic = (
        settings.aqualens_agentic_mode
        and not settings.aqualens_fake_gemini
        and bool(settings.gemini_api_keys)
        and has_clear_water
    )
    if not has_clear_water:
        LOGGER.info(
            "Session %s: too little clear water to score; skipping the agent layer.", sess.id
        )
    # Deterministic-first (M1): if an earlier assessment explained exactly these inputs, its
    # explanation still holds and no model call is needed.
    key: str | None = explanation_cache.explanation_key(
        sess, aggregates, evidence, score, mode="agentic" if use_agentic else "single"
    )
    calls_model = not settings.aqualens_fake_gemini and bool(settings.gemini_api_keys)
    reused = explanation_cache.find_reusable(db, sess, key) if calls_model else None
    if reused is not None:
        LOGGER.info(
            "Session %s: inputs identical to session %s; reusing its explanation (0 model calls).",
            sess.id,
            reused.session_id,
        )
        sess.status_message = "Nothing changed since the last assessment; reusing its explanation"
        db.add(sess)
        db.commit()
        return upsert_risk_assessment(
            db,
            sess,
            water_body,
            indices,
            score,
            reasoning.ReasoningBundle(
                recommendation=reused.recommendation,
                reasoning=reused.reasoning,
                limitations=reused.limitations,
            ),
            model_id=reused.model_id,
            reporter_summary=reused.field_brief,
            replace_reporter_summary=True,
            explanation_key=key,
            explanation_from=reused.session_id,
        )

    # The day's Gemini budget for public runs (app.services.ai_budget): past it, the same science
    # and score with the standard explanation, and no model call.
    if calls_model and not trusted and not ai_budget.allows(db, sess.requested_by):
        LOGGER.info("Session %s: daily Gemini budget for public runs used; no model call.", sess.id)
        sess.status_message = "Writing the standard explanation (today's AI budget is used)"
        db.add(sess)
        db.commit()
        aoi = sess.aoi_type.value if sess.aoi_type else None
        return upsert_risk_assessment(
            db,
            sess,
            water_body,
            indices,
            score,
            reasoning.deterministic_bundle(score, aggregates, aoi_type=aoi),
            model_id=BUDGET_NARRATOR,
            replace_reporter_summary=True,
        )

    if use_agentic:
        # Deterministic indices + numeric score are ready at this
        # point; surface an explicit handover stage before agent
        # progress messages start streaming in.
        sess.status_message = "Handing over to coordinator"
        db.add(sess)
        db.commit()
        try:
            bundle, agent_trace_id, reporter_summary_payload = _run_agent_layer(
                db=db,
                sess=sess,
                water_body=water_body,
                aggregates=aggregates,
                evidence=evidence,
                score=score,
            )
        except Exception as exc:
            LOGGER.warning(
                "Agent layer failed for session %s (%s); falling back to single-call reasoning",
                sess.id,
                exc,
            )
            key = None  # a fallback narrative is never offered for reuse
            bundle, by_model = _single_call_narrative(sess, water_body, aggregates, evidence, score)
    else:
        bundle, by_model = _single_call_narrative(sess, water_body, aggregates, evidence, score)
        if not by_model:
            key = None

    return upsert_risk_assessment(
        db,
        sess,
        water_body,
        indices,
        score,
        bundle,
        model_id=(
            "aqualens-fake-narrator"
            if settings.aqualens_fake_gemini
            else settings.gemini_model if by_model else DETERMINISTIC_NARRATOR
        ),
        agent_trace_id=agent_trace_id,
        reporter_summary=reporter_summary_payload,
        replace_reporter_summary=True,
        explanation_key=key,
    )


def _run_agent_layer(
    *,
    db: DBSession,
    sess: MonitoringSession,
    water_body: WaterBody,
    aggregates: list[IndexAggregate],
    evidence: list[FieldEvidence],
    score: RiskScore,
) -> tuple[reasoning.ReasoningBundle, UUID | None, dict | None]:
    """Run the multi-agent flow and persist the trace.

    Returns the final ``ReasoningBundle`` (always), the new
    ``AgentTrace.id`` (when persistence succeeded), and the Reporter
    summary payload (when produced).
    """
    from app.services.agent.orchestrator import run_orchestrator

    indices_payload = [
        {
            "name": agg.name.value,
            "value": finite_or_none(agg.value),
            "min_value": finite_or_none(agg.min_value),
            "max_value": finite_or_none(agg.max_value),
            "stddev": finite_or_none(agg.stddev),
            "sample_count": agg.sample_count,
            "interpretation": agg.interpretation,
            "bands": agg.bands,
        }
        for agg in aggregates
    ]
    risk_payload = {
        "score": score.score,
        "level": score.level.value,
        "urgency": score.urgency.value,
        "contributors": score.contributors,
    }
    aoi_payload = {
        "type": sess.aoi_type.value if sess.aoi_type else None,
        "water_fraction": sess.water_fraction,
    }
    evidence_payload = [
        {
            "water_color": ev.water_color.value,
            "odor": ev.odor.value,
            "algae_present": ev.algae_present,
            "dead_fish_count": ev.dead_fish_count,
            "rainfall_mm": ev.rainfall_mm,
            "complaints_count": ev.complaints_count,
            "notes": ev.notes,
            "reported_at": ev.created_at.isoformat() if ev.created_at else None,
        }
        for ev in evidence
    ]

    prior_session_count = db.exec(
        select(func.count())
        .select_from(MonitoringSession)
        .where(
            MonitoringSession.water_body_id == water_body.id,
            MonitoringSession.status == SessionStatus.COMPLETE,
            MonitoringSession.id != sess.id,
        )
    ).one()

    # Each agent emits a progress event when it starts and when it
    # finishes. We translate the structured event into both a
    # human-readable ``status_message`` (animates the existing status
    # pill) and an incremental upsert of the agent_traces row (lets
    # the Agent Trace card render the timeline as it builds).
    trace_box: dict[str, AgentTrace | None] = {"row": None}

    def _persist_progress(event: dict[str, Any]) -> None:
        phase = event.get("phase")
        agent = str(event.get("agent") or "")
        trace_payload = event.get("trace") or {}

        if phase == "started":
            sess.status_message = _AGENT_RUNNING_LABELS.get(
                agent, f"Agent running — {agent.replace('_', ' ')}…"
            )
            db.add(sess)
            db.commit()
        elif phase == "completed":
            trace_box["row"] = _upsert_agent_trace_row(db, sess, trace_payload, trace_box["row"])
            label = _AGENT_DONE_LABELS.get(agent, f"Agent finished — {agent.replace('_', ' ')}")
            sess.status_message = label
            db.add(sess)
            db.commit()

    result = run_orchestrator(
        db=db,
        water_body=water_body,
        session_id=sess.id,
        aoi_geojson=water_body.geometry or {},
        start_date=sess.start_date.isoformat(),
        end_date=sess.end_date.isoformat(),
        max_cloud_cover=sess.max_cloud_cover,
        indices=indices_payload,
        risk=risk_payload,
        aoi=aoi_payload,
        evidence=evidence_payload,
        prior_session_count=prior_session_count,
        scene_id=sess.scene_id,
        scene_capture_date=(
            sess.scene_capture_date.isoformat() if sess.scene_capture_date else None
        ),
        scene_cloud_cover=sess.scene_cloud_cover,
        on_progress=_persist_progress,
    )

    # Final write — covers the case where ``on_progress`` was never
    # invoked (orchestrator returned without entering any agent) so the
    # row still exists with whatever was compiled at the end.
    trace_row = _upsert_agent_trace_row(db, sess, result.trace_payload, trace_box["row"])

    reporter_payload = result.reporter_summary.model_dump() if result.reporter_summary else None
    return result.bundle, trace_row.id, reporter_payload


# Human-readable copy for ``status_message``. Mirrors the friendly
# labels the frontend uses for the Agent Trace scaffold so the status
# pill and the trace card tell the same story.
_AGENT_RUNNING_LABELS: dict[str, str] = {
    "coordinator": "Coordinator — planning the workflow…",
    "scout": "Scout — choosing the satellite scene…",
    "historian": "Historian — gathering trends and grounded context…",
    "analyst": "Analyst — writing the brief and self-checking it…",
    "reporter": "Reporter — writing the public summary…",
}
_AGENT_DONE_LABELS: dict[str, str] = {
    "coordinator": "Coordinator finished — plan ready",
    "scout": "Scout finished — scene selected",
    "historian": "Historian finished — context briefing ready",
    "analyst": "Analyst finished — narrative drafted",
    "reporter": "Reporter finished — citizen summary ready",
}


def _upsert_agent_trace_row(
    db: DBSession,
    sess: MonitoringSession,
    trace_payload: dict[str, Any],
    existing: AgentTrace | None,
) -> AgentTrace:
    """Insert or update the agent_traces row from a compiled payload.

    Callable many times across a session run — once per agent during
    incremental progress + a final pass at the end. Repeated calls
    mutate the same row so the UI sees the trace fill in live.
    """
    payload_runs = trace_payload.get("agent_runs") or []
    payload_plan = trace_payload.get("coordinator_plan") or {}
    if existing is None:
        existing = db.exec(select(AgentTrace).where(AgentTrace.session_id == sess.id)).one_or_none()

    if existing is None:
        existing = AgentTrace(
            session_id=sess.id,
            coordinator_plan=payload_plan,
            agent_runs=payload_runs,
            total_tokens_in=int(trace_payload.get("total_tokens_in", 0)),
            total_tokens_out=int(trace_payload.get("total_tokens_out", 0)),
            total_latency_ms=int(trace_payload.get("total_latency_ms", 0)),
            gemini_model=str(trace_payload.get("gemini_model", "gemini-3.5-flash-lite")),
        )
        db.add(existing)
    else:
        existing.coordinator_plan = payload_plan or existing.coordinator_plan
        existing.agent_runs = payload_runs
        existing.total_tokens_in = int(trace_payload.get("total_tokens_in", 0))
        existing.total_tokens_out = int(trace_payload.get("total_tokens_out", 0))
        existing.total_latency_ms = int(trace_payload.get("total_latency_ms", 0))
        existing.gemini_model = str(
            trace_payload.get("gemini_model", existing.gemini_model or "gemini-3.5-flash-lite")
        )
        existing.updated_at = utcnow()  # when the agents last wrote it (a re-run rewrites it)
    db.commit()
    db.refresh(existing)
    return existing


# The session row disappeared under a running pipeline: its water body was deleted mid-run.
DELETED_DURING_RUN = (ObjectDeletedError, StaleDataError)


# A run is in the background: it can wait longer than a map tap for its Nominatim turn.
NAME_WAIT_S = 30.0


def _name_outline(db: DBSession, water_body: WaterBody) -> None:
    """Give an outline named only by its coordinates the name of its water (or place).

    Best effort, before the imagery read: a failed lookup keeps the coordinates and never fails
    the assessment (app.services.place_names).
    """
    if not place_names.enabled() or not is_placeholder_name(water_body.name):
        return
    lat, lng = centroid_lat_lng(water_body.centroid)
    if lat is None or lng is None:
        return
    try:
        name = place_names.name_at(lng, lat, wait_s=NAME_WAIT_S)
        if name:
            water_body.name = name
            db.add(water_body)
            db.commit()
    except Exception:  # best effort: the assessment goes on with the coordinates
        LOGGER.warning("Could not name water body %s", water_body.id, exc_info=True)
        db.rollback()


def _deleted(db: DBSession, session_id: UUID) -> bool:
    db.rollback()
    return db.get(MonitoringSession, session_id) is None


def run_full(session_id: UUID) -> None:
    """Run every step of the pipeline for one session, with a heartbeat while it runs."""
    with heartbeat(session_id):
        _run_full(session_id)


def _run_full(session_id: UUID) -> None:
    meter = Meter()
    provider_bytes = 0
    started = time.perf_counter()
    with _open_session() as db, telemetry.tracer.start_as_current_span("assessment") as span:
        try:
            sess, water_body = _load_session_and_water_body(db, session_id)
        except LookupError:
            LOGGER.info("Session %s was deleted before its assessment started", session_id)
            return
        span.set_attribute("aqualens.session_id", str(sess.id))
        _set_status(db, sess, SessionStatus.PROCESSING, IMAGERY_STAGE)
        _name_outline(db, water_body)

        try:
            with telemetry.tracer.start_as_current_span("assessment.imagery"):
                bundle = retrieve_imagery(sess, water_body)
                provider_bytes = bundle.provider_bytes
                store_imagery_metadata(db, sess, bundle)
            LOGGER.info("Imagery acquired for session %s: %s", sess.id, bundle.scene_id)

            _set_status(db, sess, SessionStatus.PROCESSING, "Computing indices")
            with telemetry.tracer.start_as_current_span("assessment.indices"):
                index_bundle = compute_all(bundle.bands)
                indices = store_indices(db, sess, index_bundle.aggregates)
                quality = confidence.assess(bundle.bands, index_bundle)
                _store_aoi_classification(db, sess, index_bundle.water_fraction, quality)
                _store_bloom(db, sess, bundle.bands, index_bundle)
            LOGGER.info(
                "Indices computed for session %s · water_fraction=%.2f aoi=%s",
                sess.id,
                index_bundle.water_fraction,
                sess.aoi_type,
            )

            _set_status(db, sess, SessionStatus.PROCESSING, "Scoring risk")
            with telemetry.tracer.start_as_current_span("assessment.score_and_explain"):
                risk = score_and_explain(db, sess, water_body, indices)
            LOGGER.info("Risk %s/%s for session %s", risk.level, risk.urgency, sess.id)

            _set_status(db, sess, SessionStatus.PROCESSING, "Generating report")
            done_message = "Report ready"
            with telemetry.tracer.start_as_current_span("assessment.report"):
                evidence = _existing_evidence(db, sess)
                try:
                    generate_and_store_report(db, sess, water_body, indices, evidence, risk)
                except Exception:  # the PDF is a copy of a result that is already stored
                    LOGGER.exception("Report PDF failed for session %s", sess.id)
                    db.rollback()
                    done_message = "Assessment ready; the PDF could not be written"

            record_footprint(db, sess, meter, provider_bytes=provider_bytes)
            _set_status(db, sess, SessionStatus.COMPLETE, done_message)
            watchlist.notify_assessment(db, sess)
            span.set_attribute("aqualens.confidence", quality.level)
            telemetry.record_assessment(
                quality.level,
                None if quality.insufficient else risk.level.value,
                time.perf_counter() - started,
                "complete",
            )
        except Exception as exc:  # pragma: no cover - exercised via integration
            if isinstance(exc, DELETED_DURING_RUN) and _deleted(db, session_id):
                LOGGER.info("Session %s was deleted while it was being assessed", session_id)
                return
            LOGGER.exception("Pipeline failed for session %s", session_id)
            db.rollback()
            stage = sess.status_message  # the step that was running when it failed
            _set_status(db, sess, SessionStatus.FAILED, failure_message(exc, sess, stage))
            span.record_exception(exc)
            telemetry.record_assessment(None, None, time.perf_counter() - started, "failed")


# Network failures while reading imagery. OSError alone would also match local failures (a full
# disk, a permission error, a mail server), which must not be blamed on the satellite archive.
NETWORK_ERRORS: tuple[type[BaseException], ...] = (TimeoutError, ConnectionError, socket.gaierror)
try:  # the imagery reader's HTTP errors, where installed
    import requests

    NETWORK_ERRORS += (requests.ConnectionError, requests.Timeout)
except ImportError:  # pragma: no cover
    pass


def failure_message(exc: Exception, sess: MonitoringSession, stage: str | None = None) -> str:
    """What a person reads when an assessment stops: what happened and what to try, in plain words.

    ``stage`` is the step that was running (the status message). The archive is blamed only for a
    network failure while imagery was being fetched; anything else is "on our side". The exception
    itself goes to the log (and the trace), not to the page.
    """
    window = f"{sess.start_date:%d %b %Y} and {sess.end_date:%d %b %Y}"
    cloud = (
        f"cloud under {sess.max_cloud_cover:g} %" if sess.max_cloud_cover > 0 else "no cloud at all"
    )
    if isinstance(exc, NoClearViewError):
        return (
            f"The satellite passed between {window}, but cloud, shadow or haze covered the water "
            "every time. Try a longer window."
        )
    if isinstance(exc, SceneNotFoundError):
        return (
            f"No Sentinel-2 image of this water between {window} had {cloud}. "
            "Try a longer window or allow more cloud."
        )
    if stage == IMAGERY_STAGE and isinstance(exc, NETWORK_ERRORS):
        return (
            "The satellite archive (Microsoft Planetary Computer) did not answer in time. "
            "Try again in a few minutes."
        )
    return (
        "Something went wrong on our side while assessing this water. Try again; if it fails "
        "again, the error is in the service log."
    )


RESCORE_FAILED = (
    "The observation was saved, but scoring the assessment again failed; the result shown is the "
    "one from before it."
)
RESCORED_NO_PDF = "Assessment updated with the observation; the PDF could not be written"


def rescore_with_new_evidence(session_id: UUID) -> None:
    """Re-run scoring, narrative, and report after new evidence arrives, with a heartbeat."""
    with heartbeat(session_id):
        _rescore_with_new_evidence(session_id)


def _rescore_with_new_evidence(session_id: UUID) -> None:
    with _open_session() as db:
        try:
            sess, water_body = _load_session_and_water_body(db, session_id)
        except LookupError:
            return
        indices = list(
            db.exec(select(SpectralIndex).where(SpectralIndex.session_id == sess.id)).all()
        )
        if not indices:
            # No imagery yet — kick off the full pipeline instead.
            _run_full(session_id)  # already under this heartbeat
            return

        _set_status(db, sess, SessionStatus.PROCESSING, "Re-scoring with new evidence")
        try:
            # Only verified evidence re-scores, and only the operator or an organisation key
            # makes evidence verified: the public budget never replaces the agents' explanation.
            risk = score_and_explain(db, sess, water_body, indices, trusted=True)  # commits
        except Exception as exc:
            if isinstance(exc, DELETED_DURING_RUN) and _deleted(db, session_id):
                return
            LOGGER.exception("Re-scoring failed for session %s", session_id)
            db.rollback()
            _set_status(db, sess, SessionStatus.COMPLETE, RESCORE_FAILED)
            return
        done_message = "Updated report ready"
        try:
            evidence = _existing_evidence(db, sess)
            generate_and_store_report(db, sess, water_body, indices, evidence, risk)
        except Exception as exc:  # the PDF is a copy of the new result, which is already stored
            if isinstance(exc, DELETED_DURING_RUN) and _deleted(db, session_id):
                return
            LOGGER.exception("Report PDF failed for session %s", session_id)
            db.rollback()
            done_message = RESCORED_NO_PDF
        _set_status(db, sess, SessionStatus.COMPLETE, done_message)
