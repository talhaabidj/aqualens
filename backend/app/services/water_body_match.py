"""The water body an outline already belongs to, so the same lake is not added twice.

A tap on a lake traces the same outline every time (JRC or OpenStreetMap), and a pin dropped on
the same spot gives the same square. Without this, every visit that tapped Rawal Lake started a
new "Rawal Lake", and its history, its 12 months from space and its place in the sampling plan
split across the copies (QA doc 28, P0-1).

Same water means the two outlines overlap almost entirely: intersection over union of at least
``MIN_IOU``. A tighter or wider outline of the same lake (a box around it, part of a reservoir)
is a different area of interest and stays its own water body. A different browser key does not
share the record.
"""

from __future__ import annotations

from typing import Any

from shapely.errors import ShapelyError
from shapely.geometry import shape
from sqlmodel import Session, col, select

from app.models.water_body import WaterBody

MIN_IOU = 0.9
# Only bodies whose area is within this factor are compared: a cheap filter in SQL before shapely.
AREA_FACTOR = 1.0 / MIN_IOU


def same_water(
    db: Session, geometry: dict[str, Any], area_km2: float, owner_hash: str | None = None
) -> WaterBody | None:
    """The existing water body with (almost) the same outline, the closest match first; or None."""
    if area_km2 <= 0:
        return None
    try:
        outline = shape(geometry)
    except (ShapelyError, ValueError, TypeError, AttributeError, KeyError):
        return None
    if outline.is_empty or not outline.is_valid:
        return None
    statement = (
        select(WaterBody)
        .where(col(WaterBody.area_km2) >= area_km2 / AREA_FACTOR)
        .where(col(WaterBody.area_km2) <= area_km2 * AREA_FACTOR)
    )
    if owner_hash is not None:
        statement = statement.where(WaterBody.owner_key_hash == owner_hash)
    candidates = db.exec(statement).all()
    best: tuple[float, WaterBody] | None = None
    for body in candidates:
        try:
            other = shape(body.geometry)
            if not other.is_valid or not outline.intersects(other):
                continue
            iou = outline.intersection(other).area / outline.union(other).area
        except (ShapelyError, ValueError, TypeError, AttributeError, KeyError, ZeroDivisionError):
            continue
        if iou >= MIN_IOU and (best is None or iou > best[0]):
            best = (iou, body)
    return best[1] if best else None


__all__ = ["MIN_IOU", "same_water"]
