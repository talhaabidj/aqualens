"""Rainfall and water temperature around a session's satellite scene."""

from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import asdict
from threading import Lock
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session

from app.core.database import get_session
from app.core.owner import load_owned_session, require_owner, same_owner
from app.models.water_body import WaterBody
from app.schemas.drivers import DriversRead
from app.services import drivers
from app.utils.geo import polygon_from_geojson

router = APIRouter(prefix="/sessions", tags=["sessions"])

# Complete answers never change (past weather, past Landsat scenes), so they are kept, and so are
# answers missing only a driver whose absence is final (no clear Landsat view once its window has
# passed). Answers with an outage or NASA POWER's ~4-day lag are not, so the next request retries.
# Value: the answer and when it stops being served (None: never, it is final).
_CACHE: OrderedDict[tuple[str, str], tuple[DriversRead, float | None]] = OrderedDict()
_CACHE_MAX = 512
_LOCK = Lock()
# An answer still waiting for data (a Landsat scene may still arrive, NASA POWER's lag) is kept
# this long, so a visitor does not wait for the same searches again; an outage is not kept.
PENDING_S = 6 * 3600.0
_now = time.monotonic  # patched in tests


def to_read(result: drivers.Drivers) -> DriversRead:
    payload = asdict(result)
    payload.pop("settled", None)  # internal: which missing drivers are final
    payload.pop("outages", None)
    if result.rainfall is not None:
        rain = {k: v for k, v in payload["rainfall"].items() if k != "daily_mm"}
        rain["daily"] = [{"day": d, "mm": mm} for d, mm in result.rainfall.daily_mm]
        payload["rainfall"] = rain
    return DriversRead.model_validate(payload)


@router.get("/{session_id}/drivers", response_model=DriversRead)
def session_drivers(
    session_id: UUID,
    response: Response,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> DriversRead:
    """Rain in the week before the scene and the nearest Landsat water temperature."""
    sess = load_owned_session(db, session_id, owner_hash)
    water_body = db.get(WaterBody, sess.water_body_id)
    if water_body is None or not same_owner(water_body.owner_key_hash, owner_hash):
        raise HTTPException(status_code=404, detail="water body not found")

    key = (str(session_id), sess.scene_id or "")
    with _LOCK:
        hit = _CACHE.get(key)
    if hit is not None and (hit[1] is None or hit[1] > _now()):
        cached, expires = hit
    else:
        reference = sess.scene_capture_date.date() if sess.scene_capture_date else sess.end_date
        centre = polygon_from_geojson(water_body.geometry).representative_point()
        result = drivers.gather(water_body.geometry, centre.x, centre.y, reference)
        cached = to_read(result)
        final = set(result.unavailable) <= result.settled and (
            result.rainfall is None or result.rainfall.days_with_data == drivers.RAIN_DAYS
        )
        expires = None if final else (None if result.outages else _now() + PENDING_S)
        if final or not result.outages:
            with _LOCK:
                _CACHE[key] = (cached, None if final else expires)
                while len(_CACHE) > _CACHE_MAX:
                    _CACHE.popitem(last=False)
        else:
            expires = -1.0  # not kept
    if expires is None:
        response.headers["Cache-Control"] = "private, max-age=3600"
    elif expires > 0:
        response.headers["Cache-Control"] = "private, max-age=600"
    else:
        response.headers["Cache-Control"] = "no-store"
    return cached
