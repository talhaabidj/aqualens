"""Water body endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlmodel import Session, col, func, select

from app.core.config import get_settings
from app.core.database import get_session
from app.core.guard import limit_creations, limit_live_reads, require_operator
from app.core.owner import load_owned_water_body, require_owner, same_owner
from app.models.lab_sample import LabSample
from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody
from app.schemas.lab_sample import ForecastRead, LabMatchUp, LabSampleRead, LabSamplesUpload
from app.schemas.water_body import (
    WaterBodyBulkDelete,
    WaterBodyBulkDeleteResult,
    WaterBodyCreate,
    WaterBodyRead,
    WaterBodyUpdate,
)
from app.services import forecast as forecast_service
from app.services import lab_samples
from app.utils.geo import area_km2, centroid_geojson
from app.utils.location import stored_name

router = APIRouter(prefix="/water-bodies", tags=["water-bodies"])


@router.get("", response_model=list[WaterBodyRead])
def list_water_bodies(
    response: Response,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[WaterBody]:
    """Newest first, a page at a time; ``X-Total-Count`` is the number of water bodies in all."""
    owned = WaterBody.owner_key_hash == owner_hash
    response.headers["X-Total-Count"] = str(
        db.exec(select(func.count()).select_from(WaterBody).where(owned)).one()
    )
    statement = (
        select(WaterBody)
        .where(owned)
        .order_by(WaterBody.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(db.exec(statement).all())


@router.post(
    "",
    response_model=WaterBodyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_creations)],
)
def create_water_body(
    payload: WaterBodyCreate,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> WaterBody:
    geometry = payload.geometry.model_dump()
    centroid = centroid_geojson(geometry)
    wb = WaterBody(
        name=stored_name(payload.name, centroid),
        description=payload.description,
        geometry=geometry,
        centroid=centroid,
        area_km2=area_km2(geometry),
        source=payload.source or "user_drawn",
        drinking_water_source=payload.drinking_water_source,
        owner_key_hash=owner_hash,
    )
    db.add(wb)
    db.commit()
    db.refresh(wb)
    return wb


@router.get("/{water_body_id}", response_model=WaterBodyRead)
def get_water_body(
    water_body_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> WaterBody:
    return load_owned_water_body(db, water_body_id, owner_hash)


@router.patch(
    "/{water_body_id}", response_model=WaterBodyRead, dependencies=[Depends(require_operator)]
)
def update_water_body(
    water_body_id: UUID,
    payload: WaterBodyUpdate,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> WaterBody:
    wb = load_owned_water_body(db, water_body_id, owner_hash)

    data = payload.model_dump(exclude_unset=True)
    if not data:
        return wb

    if "name" in data and data["name"] is not None:
        wb.name = stored_name(data["name"], wb.centroid)
    if "description" in data:
        wb.description = data["description"]
    if data.get("drinking_water_source") is not None:
        wb.drinking_water_source = data["drinking_water_source"]

    db.add(wb)
    db.commit()
    db.refresh(wb)
    return wb


@router.delete(
    "/{water_body_id}",
    dependencies=[Depends(require_operator)],
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    response_class=Response,
)
def delete_water_body(
    water_body_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    """Delete a water body and (via FK cascade) all of its sessions, indices,
    field evidence, risk assessments, and reports.

    The cascade is enforced at the database level by the ``ON DELETE CASCADE``
    foreign keys declared in the initial migration; SQLAlchemy issues a single
    DELETE for the parent row.
    """
    wb = load_owned_water_body(db, water_body_id, owner_hash)
    db.delete(wb)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/bulk-delete",
    response_model=WaterBodyBulkDeleteResult,
    dependencies=[Depends(require_operator)],
)
def bulk_delete_water_bodies(
    payload: WaterBodyBulkDelete,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> WaterBodyBulkDeleteResult:
    """Delete many water bodies in a single transaction.

    Behavior is intentionally all-or-nothing: if any requested id does
    not exist, nothing is deleted and the endpoint returns 404 with the
    missing ids in the error payload.
    """
    requested_count = len(payload.ids)
    unique_ids = list(dict.fromkeys(payload.ids))
    rows = list(
        db.exec(
            select(WaterBody).where(
                WaterBody.id.in_(unique_ids),
                WaterBody.owner_key_hash == owner_hash,
            )
        ).all()
    )
    found_ids = {row.id for row in rows if same_owner(row.owner_key_hash, owner_hash)}
    missing_ids = [str(wb_id) for wb_id in unique_ids if wb_id not in found_ids]
    if missing_ids:
        raise HTTPException(
            status_code=404,
            detail={
                "message": "One or more water bodies were not found; no rows were deleted.",
                "missing_ids": missing_ids,
            },
        )

    for row in rows:
        db.delete(row)
    db.commit()
    return WaterBodyBulkDeleteResult(
        requested_count=requested_count,
        deleted_count=len(rows),
    )


@router.get("/{water_body_id}/trend")
def water_body_trend(
    water_body_id: UUID,
    request: Request,
    response: Response,
    months: int = Query(12, ge=1, le=24),
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    """One clear satellite look per month for the last ``months`` months, scored with the
    production science, with persistence above the WHO alert level and the score's direction."""
    from app.services import trend

    wb = _require_water_body(db, water_body_id, owner_hash)
    # A month that is not cached reads live imagery: rate-limited like an assessment. Offline
    # deployments (the sample provider) read nothing live.
    if not get_settings().aqualens_use_sample_provider and trend.uncached_months(
        str(wb.id), months
    ):
        limit_live_reads(request)
    result = trend.trend(str(wb.id), wb.geometry, months)
    # A gap from a transient error must not be pinned by caches; a complete view may be.
    response.headers["Cache-Control"] = "public, max-age=3600" if result["complete"] else "no-store"
    return result


# ------------------------------------------------------------------ a utility's own lab samples


@router.get("/{water_body_id}/lab-samples", response_model=list[LabSampleRead])
def list_lab_samples(
    water_body_id: UUID,
    response: Response,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> list[LabSample]:
    """The lab samples uploaded for this water body, newest first."""
    _require_water_body(db, water_body_id, owner_hash)
    response.headers["Cache-Control"] = "public, max-age=60"
    return list(
        db.exec(
            select(LabSample)
            .where(LabSample.water_body_id == water_body_id)
            .order_by(col(LabSample.sampled_at).desc())
            .limit(lab_samples.MAX_SAMPLES_PER_WATER_BODY)
        ).all()
    )


@router.post(
    "/{water_body_id}/lab-samples",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_operator)],
)
def upload_lab_samples(
    water_body_id: UUID,
    body: LabSamplesUpload,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict[str, int]:
    """Add lab samples (**Operator**): JSON rows or a CSV. Every row is checked before any is
    stored; a bad row refuses the whole upload with its row number. A row already stored is
    skipped and counted in ``skipped``."""
    _require_water_body(db, water_body_id, owner_hash)
    try:
        if body.csv is not None:
            rows = lab_samples.parse_csv(body.csv)
        elif body.samples:
            rows = lab_samples.parse_rows([s.model_dump() for s in body.samples])
        else:
            raise lab_samples.LabSampleError("send samples or csv")
    except lab_samples.LabSampleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    existing = list(
        db.exec(select(LabSample).where(LabSample.water_body_id == water_body_id)).all()
    )
    # A sample already stored (same moment, value and station) is skipped, so a file uploaded
    # twice or two overlapping exports do not weight the agreement figures towards repeated days.
    rows, skipped = lab_samples.new_rows(rows, existing)
    have = len(existing)
    if have + len(rows) > lab_samples.MAX_SAMPLES_PER_WATER_BODY:
        raise HTTPException(
            status_code=422,
            detail=f"at most {lab_samples.MAX_SAMPLES_PER_WATER_BODY} samples per water body",
        )
    for row in rows:
        db.add(LabSample(water_body_id=water_body_id, **row))
    db.commit()
    return {"added": len(rows), "skipped": skipped, "total": have + len(rows)}


@router.delete(
    "/{water_body_id}/lab-samples/{sample_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_operator)],
)
def delete_lab_sample(
    water_body_id: UUID,
    sample_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    _require_water_body(db, water_body_id, owner_hash)
    row = db.get(LabSample, sample_id)
    if row is None or row.water_body_id != water_body_id:
        raise HTTPException(status_code=404, detail="Lab sample not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{water_body_id}/lab-match", response_model=LabMatchUp)
def lab_match(
    water_body_id: UUID,
    response: Response,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    """Each lab sample beside the satellite look taken within a day of it, with the WHO band of
    each side, and how often the two agreed: how the satellite does on this water."""
    _require_water_body(db, water_body_id, owner_hash)
    samples = list(db.exec(select(LabSample).where(LabSample.water_body_id == water_body_id)).all())
    sessions = list(
        db.exec(
            select(MonitoringSession).where(
                MonitoringSession.water_body_id == water_body_id,
                MonitoringSession.owner_key_hash == owner_hash,
                MonitoringSession.status == SessionStatus.COMPLETE,
            )
        ).all()
    )
    response.headers["Cache-Control"] = "public, max-age=60"
    return lab_samples.match_ups(samples, sessions)


@router.get("/{water_body_id}/forecast", response_model=ForecastRead)
def water_body_forecast(
    water_body_id: UUID,
    response: Response,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    """What the next sample is likely to be: the last look carried forward, with how often that
    guess was right on the NOAA survey and, where this water body has lab samples, here."""
    from app.services.verification import lab_truth_snapshot

    _require_water_body(db, water_body_id, owner_hash)
    samples = list(db.exec(select(LabSample).where(LabSample.water_body_id == water_body_id)).all())
    sessions = list(
        db.exec(
            select(MonitoringSession).where(
                MonitoringSession.water_body_id == water_body_id,
                MonitoringSession.owner_key_hash == owner_hash,
                MonitoringSession.status == SessionStatus.COMPLETE,
            )
        ).all()
    )
    check = (lab_truth_snapshot() or {}).get("forecast")
    response.headers["Cache-Control"] = "public, max-age=60"
    return forecast_service.forecast(samples, sessions, check)


def _require_water_body(db: Session, water_body_id: UUID, owner_hash: str) -> WaterBody:
    return load_owned_water_body(db, water_body_id, owner_hash)
