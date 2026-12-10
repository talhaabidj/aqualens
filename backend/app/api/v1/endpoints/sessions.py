"""Monitoring session endpoints."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlmodel import Session, col, func, select

from app.core.config import get_settings
from app.core.database import get_session
from app.core.guard import limit_assessments, requester
from app.core.owner import load_owned_session, load_owned_water_body, require_owner
from app.core.tasks import InProcessJobRunner
from app.models.agent_trace import AgentTrace
from app.models.evidence import FieldEvidence
from app.models.footprint import AssessmentFootprint
from app.models.report import Report
from app.models.restatement import Restatement
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession, SessionStatus
from app.models.spectral_index import SpectralIndex
from app.models.water_body import WaterBody
from app.schemas.agent_trace import AgentTraceRead, TraceSuperseded
from app.schemas.evidence import EvidenceRead
from app.schemas.footprint import FootprintRead
from app.schemas.indices import SpectralIndexRead
from app.schemas.restatement import RestatementRead
from app.schemas.risk import RiskAssessmentRead
from app.schemas.session import (
    CitizenSummaryRead,
    ConfidenceRead,
    RestatementBrief,
    SessionCreate,
    SessionDetailRead,
    SessionListItem,
)
from app.schemas.water_body import WaterBodyRead
from app.services import water_body_match
from app.services.citizen_summary import build_citizen_summary
from app.services.pipeline import run_full
from app.services.satellite.factory import get_satellite_provider
from app.utils.geo import area_km2, centroid_geojson
from app.utils.location import stored_name
from app.utils.scene_image import scene_image

LOGGER = logging.getLogger(__name__)

router = APIRouter(prefix="/sessions", tags=["sessions"])
# A year and a day: the 12-month view on a water body is the longest window anything asks for.
MAX_WINDOW_DAYS = 366
# The first Sentinel-2 L2A images in the Planetary Computer catalogue (Sentinel-2A, June 2015).
SENTINEL2_FIRST_DAY = date(2015, 6, 27)


def _resolve_water_body(payload: SessionCreate, db: Session, owner_hash: str) -> WaterBody:
    if payload.water_body_id is not None:
        return load_owned_water_body(db, payload.water_body_id, owner_hash)

    assert payload.new_water_body is not None
    geometry = payload.new_water_body.geometry.model_dump()
    area = area_km2(geometry)
    # This browser's own copy of the same outline. A different key does not share it.
    existing = water_body_match.same_water(db, geometry, area, owner_hash)
    if existing is not None:
        return existing
    centroid = centroid_geojson(geometry)
    wb = WaterBody(
        name=stored_name(payload.new_water_body.name, centroid),
        description=payload.new_water_body.description,
        geometry=geometry,
        centroid=centroid,
        area_km2=area,
        source=payload.new_water_body.source,
        drinking_water_source=payload.new_water_body.drinking_water_source,
        owner_key_hash=owner_hash,
    )
    db.add(wb)
    db.commit()
    db.refresh(wb)
    return wb


def _default_window() -> tuple[date, date]:
    settings = get_settings()
    end = date.today()
    start = end - timedelta(days=settings.default_lookback_days)
    return start, end


def _centroid_lat_lng(centroid: dict[str, object] | None) -> tuple[float | None, float | None]:
    if not isinstance(centroid, dict):
        return None, None
    raw = centroid.get("coordinates")
    if not isinstance(raw, list | tuple) or len(raw) < 2:
        return None, None
    lon, lat = raw[0], raw[1]
    if not isinstance(lon, int | float) or not isinstance(lat, int | float):
        return None, None
    return float(lat), float(lon)


@router.post(
    "",
    response_model=SessionDetailRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_assessments)],
)
def create_session(
    payload: SessionCreate,
    background: BackgroundTasks,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> SessionDetailRead:
    default_start, default_end = _default_window()
    start_date = payload.start_date or default_start
    end_date = payload.end_date or default_end
    # Checked before the water body is resolved, so a rejected request creates nothing.
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date")
    if start_date > date.today():
        raise HTTPException(
            status_code=422, detail="The window starts in the future; there is no imagery yet."
        )
    if end_date < SENTINEL2_FIRST_DAY:
        raise HTTPException(
            status_code=422,
            detail=f"Sentinel-2 images start on {SENTINEL2_FIRST_DAY:%d %b %Y}; choose a later window.",
        )
    if (end_date - start_date).days > MAX_WINDOW_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"The window is longer than {MAX_WINDOW_DAYS} days; choose a shorter one.",
        )
    wb = _resolve_water_body(payload, db, owner_hash)

    if payload.water_body_id is not None and not payload.force:
        existing = _already_assessed_newest_scene(
            db, wb, start_date, end_date, payload.max_cloud_cover, owner_hash
        )
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            response.headers["X-AquaLens-Reused"] = "scene"
            return get_session_detail(existing.id, db, owner_hash)

    sess = MonitoringSession(
        water_body_id=wb.id,
        owner_key_hash=owner_hash,
        start_date=start_date,
        end_date=end_date,
        max_cloud_cover=payload.max_cloud_cover,
        status=SessionStatus.PENDING,
        requested_by=requester(request, db),
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)

    runner = InProcessJobRunner(background)
    runner.enqueue(run_full, sess.id)

    return _build_detail(db, sess, wb, [], [], None, None)


def _already_assessed_newest_scene(
    db: Session,
    wb: WaterBody,
    start_date: date,
    end_date: date,
    max_cloud_cover: float,
    owner_hash: str,
) -> MonitoringSession | None:
    """The completed assessment of this water body that already read the newest scene the
    catalogue offers for the window, or None. Re-assessing the same scene gives the same picture
    and costs an imagery read, so the API returns that assessment instead (unless ``force``). A
    catalogue that cannot be asked gives None: the run then goes ahead as before."""
    try:
        newest = get_satellite_provider().newest_scene_id(
            geometry=wb.geometry,
            start_date=start_date,
            end_date=end_date,
            max_cloud_cover=max_cloud_cover,
        )
    except Exception:
        LOGGER.warning(
            "Could not ask the catalogue for the newest scene of %s", wb.id, exc_info=True
        )
        return None
    if not newest:
        return None
    return db.exec(
        select(MonitoringSession)
        .where(
            MonitoringSession.water_body_id == wb.id,
            MonitoringSession.owner_key_hash == owner_hash,
            MonitoringSession.status == SessionStatus.COMPLETE,
            MonitoringSession.scene_id == newest,
        )
        .order_by(col(MonitoringSession.created_at).desc())
    ).first()


@router.get("", response_model=list[SessionListItem])
def list_sessions(
    response: Response,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
    water_body_id: UUID | None = None,
    latest: bool = Query(False, description="Only each water body's newest completed assessment."),
    limit: int = Query(20, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[SessionListItem]:
    """Newest first, a page at a time; ``X-Total-Count`` is the number of rows in all.

    ``latest=true`` answers what an overview needs, each water body's newest completed look,
    however many assessments there are (one window query, not a client-side scan of a page).
    """
    in_body = [MonitoringSession.owner_key_hash == owner_hash]
    if water_body_id is not None:
        in_body.append(MonitoringSession.water_body_id == water_body_id)
    if latest:
        newest = (
            select(
                MonitoringSession.id,
                func.row_number()
                .over(
                    partition_by=MonitoringSession.water_body_id,
                    order_by=col(MonitoringSession.created_at).desc(),
                )
                .label("rank"),
            )
            .where(MonitoringSession.status == SessionStatus.COMPLETE, *in_body)
            .subquery()
        )
        chosen = select(newest.c.id).where(newest.c.rank == 1)
    else:
        chosen = select(MonitoringSession.id).where(*in_body)
    ids = chosen.subquery()
    response.headers["X-Total-Count"] = str(db.exec(select(func.count()).select_from(ids)).one())
    statement = (
        select(MonitoringSession, WaterBody, RiskAssessment)
        .join(WaterBody, MonitoringSession.water_body_id == WaterBody.id)
        .outerjoin(RiskAssessment, RiskAssessment.session_id == MonitoringSession.id)
        .where(col(MonitoringSession.id).in_(select(ids.c.id)))
        .order_by(col(MonitoringSession.created_at).desc())
        .offset(offset)
        .limit(limit)
    )

    rows = db.exec(statement).all()
    restated = _newest_restatements(db, [sess.id for sess, _, _ in rows])
    items: list[SessionListItem] = []
    for sess, wb, risk in rows:
        lat, lng = _centroid_lat_lng(wb.centroid)
        risk = None if _unscored(sess) else risk
        items.append(
            SessionListItem(
                id=sess.id,
                water_body_id=sess.water_body_id,
                water_body_name=wb.name,
                water_body_latitude=lat,
                water_body_longitude=lng,
                start_date=sess.start_date,
                end_date=sess.end_date,
                status=sess.status,
                risk_level=risk.level.value if risk else None,
                risk_score=risk.score if risk else None,
                confidence=(sess.quality or {}).get("level"),
                scene_capture_date=sess.scene_capture_date,
                scene_cloud_cover=sess.scene_cloud_cover,
                scene_image=scene_image(sess.scene_id, wb.geometry),
                # An unscored look publishes no level, so no restatement of one either.
                restated=None if _unscored(sess) else restated.get(sess.id),
                created_at=sess.created_at,
                updated_at=sess.updated_at,
            )
        )
    return items


def _newest_restatements(db: Session, session_ids: list[UUID]) -> dict[UUID, RestatementBrief]:
    """The newest restatement per session, in one query, for a page of list items."""
    if not session_ids:
        return {}
    rows = db.exec(
        select(Restatement)
        .where(col(Restatement.session_id).in_(session_ids))
        .order_by(col(Restatement.created_at).desc())
    ).all()
    out: dict[UUID, RestatementBrief] = {}
    for r in rows:
        if r.session_id in out:
            continue
        out[r.session_id] = RestatementBrief(
            from_version=r.from_version,
            to_version=r.to_version,
            old_score=r.old_score,
            old_level=r.old_level,
            new_level=r.new_level,
            at=r.created_at,
        )
    return out


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    response_class=Response,
)
def delete_failed_session(
    session_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    """Remove a failed run. Completed assessments are a record (they can be restated and cited)
    and are never deleted one by one; delete the water body to remove its history."""
    sess = load_owned_session(db, session_id, owner_hash)
    if sess.status != SessionStatus.FAILED:
        raise HTTPException(status_code=409, detail="Only failed runs can be removed.")
    db.delete(sess)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{session_id}", response_model=SessionDetailRead)
def get_session_detail(
    session_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> SessionDetailRead:
    sess = load_owned_session(db, session_id, owner_hash)
    wb = db.get(WaterBody, sess.water_body_id)
    if wb is None:
        raise HTTPException(status_code=500, detail="Session has no water body")

    indices = list(
        db.exec(
            select(SpectralIndex)
            .where(SpectralIndex.session_id == sess.id)
            .order_by(SpectralIndex.name)
        )
    )
    evidence = list(
        db.exec(
            select(FieldEvidence)
            .where(FieldEvidence.session_id == sess.id)
            .order_by(FieldEvidence.created_at.desc())
        )
    )
    risk = db.exec(select(RiskAssessment).where(RiskAssessment.session_id == sess.id)).one_or_none()
    report = db.exec(select(Report).where(Report.session_id == sess.id)).one_or_none()

    return _build_detail(db, sess, wb, indices, evidence, risk, report)


def _require_session(db: Session, session_id: UUID, owner_hash: str) -> MonitoringSession:
    """The session, or 404: an unknown id is not the same as a session with nothing yet."""
    return load_owned_session(db, session_id, owner_hash)


@router.get("/{session_id}/indices", response_model=list[SpectralIndexRead])
def list_indices(
    session_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> list[SpectralIndex]:
    _require_session(db, session_id, owner_hash)
    rows = list(
        db.exec(
            select(SpectralIndex)
            .where(SpectralIndex.session_id == session_id)
            .order_by(SpectralIndex.name)
        )
    )
    return rows


@router.get("/{session_id}/risk", response_model=RiskAssessmentRead | None)
def get_risk(
    session_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> RiskAssessment | None:
    _require_session(db, session_id, owner_hash)
    return db.exec(
        select(RiskAssessment).where(RiskAssessment.session_id == session_id)
    ).one_or_none()


@router.get("/{session_id}/trace", response_model=AgentTraceRead)
def get_agent_trace(
    session_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> AgentTraceRead:
    """Return the multi-agent execution trace for this session.

    404 when the session pre-dates the agent layer or was processed
    with ``AQUALENS_AGENTIC_MODE=false`` / ``AQUALENS_FAKE_GEMINI=1``.
    """
    load_owned_session(db, session_id, owner_hash)
    trace = db.exec(select(AgentTrace).where(AgentTrace.session_id == session_id)).one_or_none()
    if trace is None:
        raise HTTPException(status_code=404, detail="No agent trace for this session")
    read = AgentTraceRead.model_validate(trace)
    # Restatements after the agents last wrote the trace: the first says which result they wrote
    # about, the last what the result is now (several science releases may have restated it).
    after = list(
        db.exec(
            select(Restatement)
            .where(Restatement.session_id == session_id, Restatement.created_at >= trace.updated_at)
            .order_by(Restatement.created_at)
        )
    )
    if after:
        first, last = after[0], after[-1]
        read.superseded = TraceSuperseded(
            from_version=first.from_version,
            to_version=last.to_version,
            old_score=round(first.old_score * 100, 1),
            new_score=round(last.new_score * 100, 1),
            old_level=first.old_level,
            new_level=last.new_level,
            restated_at=last.created_at,
        )
    return read


def _unscored(sess: MonitoringSession) -> bool:
    """True when the satellite saw too little clear water to score (confidence ``insufficient``)."""
    return (sess.quality or {}).get("level") == "insufficient"


def _build_detail(
    db: Session,
    sess: MonitoringSession,
    wb: WaterBody,
    indices: list[SpectralIndex],
    evidence: list[FieldEvidence],
    risk: RiskAssessment | None,
    report: Report | None,
) -> SessionDetailRead:
    risk_full = RiskAssessmentRead.model_validate(risk) if risk else None
    # A look with too little clear water has no score: the API never publishes a level for it. The
    # citizen summary still gets the stored risk, because it returns the "not enough clear water"
    # summary before it reads any risk value.
    risk_read = None if _unscored(sess) else risk_full
    summary = build_citizen_summary(
        risk=risk_full,
        aoi_type=sess.aoi_type,
        water_fraction=sess.water_fraction,
        evidence_count=sum(1 for e in evidence if e.verified),
        reporter_payload=risk.field_brief if risk else None,
        quality=sess.quality,
        share_above_12=(sess.bloom or {}).get("share_above_12"),
    )
    return SessionDetailRead(
        id=sess.id,
        water_body=WaterBodyRead.model_validate(wb),
        start_date=sess.start_date,
        end_date=sess.end_date,
        max_cloud_cover=sess.max_cloud_cover,
        status=sess.status,
        status_message=sess.status_message,
        scene_id=sess.scene_id,
        scene_capture_date=sess.scene_capture_date,
        scene_cloud_cover=sess.scene_cloud_cover,
        scene_provider=sess.scene_provider,
        scene_thumbnail_url=sess.scene_thumbnail_url,
        scene_image=scene_image(sess.scene_id, wb.geometry),
        scene_metadata=sess.scene_metadata,
        water_fraction=sess.water_fraction,
        aoi_type=sess.aoi_type,
        quality=ConfidenceRead.model_validate(sess.quality) if sess.quality else None,
        bloom=sess.bloom,
        indices=[SpectralIndexRead.model_validate(idx) for idx in indices],
        evidence=[EvidenceRead.model_validate(ev) for ev in evidence],
        risk=risk_read,
        citizen_summary=CitizenSummaryRead(**summary.model_dump()) if summary else None,
        report_id=report.id if report else None,
        restatements=[
            RestatementRead.model_validate(r)
            for r in db.exec(
                select(Restatement)
                .where(Restatement.session_id == sess.id)
                .order_by(Restatement.created_at.desc())
            ).all()
        ],
        footprint=_footprint(db, sess),
        created_at=sess.created_at,
        updated_at=sess.updated_at,
    )


def _footprint(db: Session, sess: MonitoringSession) -> FootprintRead | None:
    row = db.exec(
        select(AssessmentFootprint).where(AssessmentFootprint.session_id == sess.id)
    ).first()
    return FootprintRead.model_validate(row.receipt) if row else None
