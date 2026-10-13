"""Rainfall and water temperature around a session's satellite scene."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict
from threading import Lock
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session

from app.core.database import get_session
from app.models.session import MonitoringSession
from app.models.water_body import WaterBody
from app.schemas.drivers import DriversRead
from app.services import drivers
from app.utils.geo import polygon_from_geojson

router = APIRouter(prefix="/sessions", tags=["sessions"])

# Complete answers never change (past weather, past Landsat scenes), so they are kept; answers
# with a missing source are not, so the next request retries (e.g. NASA POWER's ~4-day lag).
_CACHE: OrderedDict[tuple[str, str], DriversRead] = OrderedDict()
_CACHE_MAX = 512
_LOCK = Lock()


def to_read(result: drivers.Drivers) -> DriversRead:
    payload = asdict(result)
    if result.rainfall is not None:
        rain = {k: v for k, v in payload["rainfall"].items() if k != "daily_mm"}
        rain["daily"] = [{"day": d, "mm": mm} for d, mm in result.rainfall.daily_mm]
        payload["rainfall"] = rain
    return DriversRead.model_validate(payload)


@router.get("/{session_id}/drivers", response_model=DriversRead)
def session_drivers(
    session_id: UUID, response: Response, db: Session = Depends(get_session)
) -> DriversRead:
    """Rain in the week before the scene and the nearest Landsat water temperature."""
    sess = db.get(MonitoringSession, session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="session not found")
    water_body = db.get(WaterBody, sess.water_body_id)
    if water_body is None:
        raise HTTPException(status_code=404, detail="water body not found")

    key = (str(session_id), sess.scene_id or "")
    with _LOCK:
        cached = _CACHE.get(key)
    if cached is None:
        reference = sess.scene_capture_date.date() if sess.scene_capture_date else sess.end_date
        centre = polygon_from_geojson(water_body.geometry).representative_point()
        result = drivers.gather(water_body.geometry, centre.x, centre.y, reference)
        cached = to_read(result)
        complete = not result.unavailable and (
            result.rainfall is None or result.rainfall.days_with_data == drivers.RAIN_DAYS
        )
        if complete:
            with _LOCK:
                _CACHE[key] = cached
                while len(_CACHE) > _CACHE_MAX:
                    _CACHE.popitem(last=False)
    response.headers["Cache-Control"] = "private, max-age=3600" if key in _CACHE else "no-store"
    return cached
