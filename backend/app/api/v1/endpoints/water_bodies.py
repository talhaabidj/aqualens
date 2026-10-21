"""Water body endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlmodel import Session, func, select

from app.core.config import get_settings
from app.core.database import get_session
from app.core.guard import limit_creations, limit_live_reads, require_operator
from app.models.water_body import WaterBody
from app.schemas.water_body import (
    WaterBodyBulkDelete,
    WaterBodyBulkDeleteResult,
    WaterBodyCreate,
    WaterBodyRead,
    WaterBodyUpdate,
)
from app.utils.geo import area_km2, centroid_geojson
from app.utils.location import stored_name

router = APIRouter(prefix="/water-bodies", tags=["water-bodies"])


@router.get("", response_model=list[WaterBodyRead])
def list_water_bodies(
    response: Response,
    db: Session = Depends(get_session),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[WaterBody]:
    """Newest first, a page at a time; ``X-Total-Count`` is the number of water bodies in all."""
    response.headers["X-Total-Count"] = str(
        db.exec(select(func.count()).select_from(WaterBody)).one()
    )
    statement = select(WaterBody).order_by(WaterBody.created_at.desc()).offset(offset).limit(limit)
    return list(db.exec(statement).all())


@router.post(
    "",
    response_model=WaterBodyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_creations)],
)
def create_water_body(payload: WaterBodyCreate, db: Session = Depends(get_session)) -> WaterBody:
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
    )
    db.add(wb)
    db.commit()
    db.refresh(wb)
    return wb


@router.get("/{water_body_id}", response_model=WaterBodyRead)
def get_water_body(water_body_id: UUID, db: Session = Depends(get_session)) -> WaterBody:
    wb = db.get(WaterBody, water_body_id)
    if wb is None:
        raise HTTPException(status_code=404, detail="Water body not found")
    return wb


@router.patch(
    "/{water_body_id}", response_model=WaterBodyRead, dependencies=[Depends(require_operator)]
)
def update_water_body(
    water_body_id: UUID,
    payload: WaterBodyUpdate,
    db: Session = Depends(get_session),
) -> WaterBody:
    wb = db.get(WaterBody, water_body_id)
    if wb is None:
        raise HTTPException(status_code=404, detail="Water body not found")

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
def delete_water_body(water_body_id: UUID, db: Session = Depends(get_session)) -> Response:
    """Delete a water body and (via FK cascade) all of its sessions, indices,
    field evidence, risk assessments, and reports.

    The cascade is enforced at the database level by the ``ON DELETE CASCADE``
    foreign keys declared in the initial migration; SQLAlchemy issues a single
    DELETE for the parent row.
    """
    wb = db.get(WaterBody, water_body_id)
    if wb is None:
        raise HTTPException(status_code=404, detail="Water body not found")
    db.delete(wb)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/bulk-delete",
    response_model=WaterBodyBulkDeleteResult,
    dependencies=[Depends(require_operator)],
)
def bulk_delete_water_bodies(
    payload: WaterBodyBulkDelete, db: Session = Depends(get_session)
) -> WaterBodyBulkDeleteResult:
    """Delete many water bodies in a single transaction.

    Behavior is intentionally all-or-nothing: if any requested id does
    not exist, nothing is deleted and the endpoint returns 404 with the
    missing ids in the error payload.
    """
    requested_count = len(payload.ids)
    unique_ids = list(dict.fromkeys(payload.ids))
    rows = list(db.exec(select(WaterBody).where(WaterBody.id.in_(unique_ids))).all())
    found_ids = {row.id for row in rows}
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
) -> dict:
    """One clear satellite look per month for the last ``months`` months, scored with the
    production science, with persistence above the WHO alert level and the score's direction."""
    from app.services import trend

    wb = db.get(WaterBody, water_body_id)
    if wb is None:
        raise HTTPException(status_code=404, detail="Water body not found")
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
