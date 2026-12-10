"""Open data: completed assessments as a STAC catalogue and as CSV (app.services.exports)."""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func
from sqlmodel import Session, select

from app.core.config import get_settings
from app.core.database import get_session
from app.core.owner import require_owner
from app.models.footprint import AssessmentFootprint
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession, SessionStatus
from app.models.spectral_index import SpectralIndex
from app.models.water_body import WaterBody
from app.services import exports

router = APIRouter(tags=["open data"])


def _bases(request: Request) -> tuple[str, str]:
    api_base = str(request.base_url).rstrip("/") + "/api/v1"
    origins = get_settings().cors_origins_list
    return api_base, (origins[0] if origins else str(request.base_url).rstrip("/"))


def _completed(db: Session, water_body_id: UUID | None = None, *, owner_hash: str):
    statement = (
        select(MonitoringSession, WaterBody, RiskAssessment)
        .join(WaterBody, MonitoringSession.water_body_id == WaterBody.id)
        .join(RiskAssessment, RiskAssessment.session_id == MonitoringSession.id)
        .where(
            MonitoringSession.status == SessionStatus.COMPLETE,
            MonitoringSession.owner_key_hash == owner_hash,
        )
    )
    if water_body_id is not None:
        statement = statement.where(MonitoringSession.water_body_id == water_body_id)
    return statement


def _items(db: Session, rows, request: Request) -> list[dict]:
    api_base, site_base = _bases(request)
    ids = [sess.id for sess, _, _ in rows]
    indices: dict[UUID, list[SpectralIndex]] = {}
    for idx in db.exec(select(SpectralIndex).where(SpectralIndex.session_id.in_(ids))).all():
        indices.setdefault(idx.session_id, []).append(idx)
    footprints = {
        f.session_id: f
        for f in db.exec(
            select(AssessmentFootprint).where(AssessmentFootprint.session_id.in_(ids))
        ).all()
    }
    return [
        exports.stac_item(
            sess,
            wb,
            risk,
            indices.get(sess.id, []),
            footprints.get(sess.id),
            api_base=api_base,
            site_base=site_base,
        )
        for sess, wb, risk in rows
    ]


@router.get("/stac")
def stac_collection(
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    """The STAC Collection of this browser's completed assessments."""
    rows = db.exec(_completed(db, owner_hash=owner_hash)).all()
    bboxes = [exports.bbox(wb.geometry) for _, wb, _ in rows] or [[-180.0, -90.0, 180.0, 90.0]]
    dates = sorted(s.scene_capture_date for s, _, _ in rows if s.scene_capture_date)
    spatial = [
        min(b[0] for b in bboxes),
        min(b[1] for b in bboxes),
        max(b[2] for b in bboxes),
        max(b[3] for b in bboxes),
    ]
    temporal = [
        exports.iso(dates[0]) if dates else None,
        exports.iso(dates[-1]) if dates else None,
    ]
    return exports.collection(
        _bases(request)[0], spatial=spatial, temporal=temporal, count=len(rows)
    )


@router.get("/stac/items")
def stac_items(
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
    water_body_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> Response:
    """Completed assessments as a STAC ItemCollection, newest first, with a `next` link."""
    total = db.exec(
        select(func.count()).select_from(
            _completed(db, water_body_id, owner_hash=owner_hash).subquery()
        )
    ).one()
    rows = db.exec(
        _completed(db, water_body_id, owner_hash=owner_hash)
        .order_by(MonitoringSession.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    api_base = _bases(request)[0]
    links = [{"rel": "root", "href": f"{api_base}/stac", "type": "application/json"}]
    if offset + limit < total:
        query = f"limit={limit}&offset={offset + limit}" + (
            f"&water_body_id={water_body_id}" if water_body_id else ""
        )
        links.append(
            {
                "rel": "next",
                "href": f"{api_base}/stac/items?{query}",
                "type": "application/geo+json",
            }
        )
    body = {"type": "FeatureCollection", "features": _items(db, rows, request), "numberMatched": total,
            "numberReturned": len(rows), "links": links}  # fmt: skip
    return Response(content=_json(body), media_type="application/geo+json")


@router.get("/stac/items/{session_id}")
def stac_item(
    session_id: UUID,
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    rows = db.exec(
        _completed(db, owner_hash=owner_hash).where(MonitoringSession.id == session_id)
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="No completed assessment with this id")
    return Response(content=_json(_items(db, rows, request)[0]), media_type="application/geo+json")


@router.get("/exports/assessments.csv")
def assessments_csv(
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
    water_body_id: UUID | None = None,
) -> Response:
    """Every completed assessment (optionally of one water body) as CSV."""
    rows = db.exec(
        _completed(db, water_body_id, owner_hash=owner_hash).order_by(
            MonitoringSession.created_at.desc()
        )
    ).all()
    return Response(
        content=exports.csv_text(_items(db, rows, request)),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="aqualens-assessments.csv"'},
    )


@router.get("/exports/assessments.geojson")
def assessments_geojson(
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
    water_body_id: UUID | None = None,
    latest: bool = False,
) -> Response:
    """Completed assessments as a GeoJSON FeatureCollection for GIS tools: water-body outlines
    with flat properties. ``latest=true`` keeps the newest assessment of each water body."""
    rows = db.exec(
        _completed(db, water_body_id, owner_hash=owner_hash).order_by(
            MonitoringSession.created_at.desc()
        )
    ).all()
    return Response(
        content=_json(exports.geojson(_items(db, rows, request), latest=latest)),
        media_type="application/geo+json",
        headers={"Content-Disposition": 'attachment; filename="aqualens-assessments.geojson"'},
    )


@router.get("/exports/gems.csv")
def gems_csv(
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
    water_body_id: UUID | None = None,
) -> Response:
    """Scored assessments as GEMS/Water-style long rows (station, date, parameter, value, unit,
    method, data quality): supplementary Earth-observation indicators for SDG 6.3.2 Level 2."""
    rows = db.exec(
        _completed(db, water_body_id, owner_hash=owner_hash).order_by(
            MonitoringSession.created_at.desc()
        )
    ).all()
    return Response(
        content=exports.gems_csv_text(_items(db, rows, request)),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="aqualens-gems-eo-indicators.csv"',
            "X-AquaLens-Note": exports.GEMS_NOTE,
        },
    )


def _json(body: dict) -> str:
    return json.dumps(body, default=str)
