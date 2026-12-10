"""Schemas for snapping a tap to a water body outline."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.water_body import GeoJSONPolygon


class SurfaceWaterSnap(BaseModel):
    geometry: GeoJSONPolygon = Field(description="Water outline; interior rings are islands.")
    area_km2: float = Field(description="Geodesic area of the outline.")
    permanent_fraction: float | None = Field(
        ge=0,
        le=1,
        description=(
            "Share of the outline's water pixels that are water >= 90 % of the time (JRC); "
            "None for an OpenStreetMap outline."
        ),
    )
    distance_m: float = Field(
        ge=0, description="Tap-to-water distance; 0 when the tap is on water."
    )
    clipped: bool = Field(
        description="True when a large lake was clipped to the max_side_km square."
    )
    eroded: bool = Field(description="True when the outline is set back one pixel from the shore.")
    threshold: int | None = Field(
        description="JRC water occurrence threshold, percent of observations; None for OpenStreetMap."
    )
    source: str = Field(
        default="jrc_gsw",
        description="'jrc_gsw' (JRC Global Surface Water) or 'osm' (OpenStreetMap).",
    )
    source_items: list[str]
    attribution: str
    name: str | None = Field(
        default=None,
        description="OpenStreetMap name of the water (else 'Near <place>'); None if unknown.",
    )
