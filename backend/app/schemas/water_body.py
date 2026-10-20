"""Water body request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.text import Line, Prose
from app.utils.geo import MAX_AREA_KM2, MIN_AREA_KM2

__all__ = ["MAX_AREA_KM2", "MIN_AREA_KM2"]


class GeoJSONPolygon(BaseModel):
    """Minimal GeoJSON polygon validator.

    Accepts a single-ring polygon with longitude/latitude pairs. The
    first and last vertex must be equal to close the ring.
    """

    type: str = Field(..., pattern="^Polygon$")
    coordinates: list[list[list[float]]]

    @field_validator("coordinates")
    @classmethod
    def _validate_ring(cls, value: list[list[list[float]]]) -> list[list[list[float]]]:
        if not value or not value[0]:
            raise ValueError("polygon must have at least one ring with vertices")
        ring = value[0]
        if len(ring) < 4:
            raise ValueError("polygon ring must have at least 4 positions (3 unique + closure)")
        if ring[0] != ring[-1]:
            raise ValueError("polygon ring must be closed (first and last vertex equal)")
        for vertex in ring:
            if len(vertex) < 2:
                raise ValueError("each vertex must be [lon, lat]")
            lon, lat = vertex[0], vertex[1]
            if not -180 <= lon <= 180:
                raise ValueError(f"longitude out of range: {lon}")
            if not -90 <= lat <= 90:
                raise ValueError(f"latitude out of range: {lat}")
        lons = [vertex[0] for vertex in ring]
        # A ring that jumps from +179 to -179 is a small polygon across the 180° meridian, but its
        # bounds span the globe, and every read would cover a 360° strip.
        if max(lons) - min(lons) > 180:
            raise ValueError(
                "The outline crosses the 180° meridian; draw it on one side of the line."
            )
        return value

    @model_validator(mode="after")
    def _validate_shape(self) -> GeoJSONPolygon:
        from shapely.validation import explain_validity

        from app.utils.geo import area_km2, polygon_from_geojson

        geometry = self.model_dump()
        polygon = polygon_from_geojson(geometry)
        if not polygon.is_valid and "Self-intersection" in explain_validity(polygon):
            raise ValueError("The outline crosses itself; draw it again without crossing lines.")
        area = area_km2(geometry)
        if not polygon.is_valid or area < MIN_AREA_KM2:
            raise ValueError("The outline has almost no area; draw it around the water.")
        if area > MAX_AREA_KM2:
            raise ValueError(
                f"The outline covers {area:,.0f} km²; the limit is {MAX_AREA_KM2:,.0f} km² "
                "(about 50 km by 50 km). Draw it around the part of the water you sample."
            )
        return self


class WaterBodyCreate(BaseModel):
    name: Line = Field(..., min_length=1, max_length=160)
    description: Prose | None = Field(default=None, max_length=1000)
    geometry: GeoJSONPolygon
    source: Line | None = Field(default=None, max_length=80)
    drinking_water_source: bool = False


class WaterBodyUpdate(BaseModel):
    """Partial update — only fields present are applied."""

    name: Line | None = Field(default=None, min_length=1, max_length=160)
    description: Prose | None = Field(default=None, max_length=1000)
    drinking_water_source: bool | None = None


class WaterBodyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    geometry: dict[str, Any]
    centroid: dict[str, Any] | None
    area_km2: float | None
    source: str | None
    drinking_water_source: bool = False
    created_at: datetime
    updated_at: datetime


class WaterBodyBulkDelete(BaseModel):
    """Transactional bulk-delete payload for water bodies."""

    ids: list[UUID] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Water body ids to delete in one transaction.",
    )


class WaterBodyBulkDeleteResult(BaseModel):
    """Bulk-delete result summary returned to the UI."""

    requested_count: int
    deleted_count: int
