"""Surface-water lookups (JRC Global Surface Water)."""

from __future__ import annotations

import logging
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Query, Response
from shapely.geometry import shape

from app.schemas.surface_water import SurfaceWaterSnap
from app.services import place_names, surface_water

LOGGER = logging.getLogger(__name__)
router = APIRouter(prefix="/surface-water", tags=["surface-water"])


@router.get("/snap", response_model=SurfaceWaterSnap)
def snap_to_water(
    response: Response,
    lon: float = Query(ge=-180, le=180),
    lat: float = Query(ge=-80, le=80, description="JRC GSW covers 80 S to 80 N."),
    max_distance_m: float = Query(default=1_000, ge=0, le=5_000),
    max_side_km: float = Query(default=6, ge=0.5, le=20),
    threshold: int = Query(default=50, ge=1, le=100),
) -> SurfaceWaterSnap:
    """Outline of the water body under (or nearest to) a tapped point, ready to use as an AOI."""
    params = surface_water.SnapParams(
        threshold=threshold, max_distance_m=max_distance_m, max_side_km=max_side_km
    )
    try:
        result = surface_water.snap(lon, lat, params)
    except surface_water.NoSurfaceWaterError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # upstream catalogue or COG read failure
        LOGGER.exception("surface-water snap failed at %s,%s", lat, lon)
        raise HTTPException(
            status_code=502, detail="surface-water data is unavailable right now; try again"
        ) from exc
    # The JRC record is static (1984-2020); answers can be cached by the browser and CDN.
    response.headers["Cache-Control"] = "public, max-age=86400"
    payload = asdict(result)
    payload["source_items"] = list(result.source_items)
    # Named from a point inside the traced water, so a tap beside the lake still names the lake.
    inside = shape(result.geometry).representative_point()
    payload["name"] = place_names.name_at(inside.x, inside.y)
    if payload["name"] is None and place_names.enabled():
        response.headers["Cache-Control"] = "public, max-age=300"  # the lookup may answer later
    return SurfaceWaterSnap.model_validate(payload)
