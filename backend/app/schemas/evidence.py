"""Field evidence schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.evidence import Odor, WaterColor
from app.schemas.text import Line, Prose

# Upper bounds a field observation can honestly reach: the world's 24-hour rainfall record is about
# 1,825 mm (Réunion, 1966), and no single visit counts more than a hundred thousand of anything.
MAX_RAIN_24H_MM = 2000.0
MAX_COUNT = 100_000


class EvidenceCreate(BaseModel):
    water_color: WaterColor
    odor: Odor
    algae_present: bool = False
    dead_fish_count: int = Field(default=0, ge=0, le=MAX_COUNT)
    rainfall_mm: float = Field(default=0.0, ge=0.0, le=MAX_RAIN_24H_MM, allow_inf_nan=False)
    complaints_count: int = Field(default=0, ge=0, le=MAX_COUNT)
    notes: Prose | None = Field(default=None, max_length=2000)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    reporter_name: Line | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _position_is_a_pair(self) -> EvidenceCreate:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("give both latitude and longitude, or neither")
        return self


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    water_color: WaterColor
    odor: Odor
    algae_present: bool
    dead_fish_count: int
    rainfall_mm: float
    complaints_count: int
    notes: str | None
    photo_url: str | None
    latitude: float | None
    longitude: float | None
    reporter_name: str | None
    verified: bool
    created_at: datetime
