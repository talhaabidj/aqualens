"""Schemas for a utility's own lab samples (app.services.lab_samples)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LabSampleIn(BaseModel):
    sampled_at: str = Field(description="A date (YYYY-MM-DD) or ISO time; UTC when no zone.")
    chla_ug_l: float
    latitude: float | None = None
    longitude: float | None = None
    station: str | None = Field(default=None, max_length=120)
    source: str | None = Field(default=None, max_length=120)


class LabSamplesUpload(BaseModel):
    """Rows as JSON, or a CSV with a header row (``sampled_at, chla_ug_l[, latitude, longitude,
    station, source]``; the GEMS export's ``sample_date`` and ``value`` are accepted)."""

    samples: list[LabSampleIn] | None = None
    csv: str | None = Field(default=None, max_length=2_000_000)


class LabSampleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    water_body_id: UUID
    sampled_at: datetime
    chla_ug_l: float
    latitude: float | None = None
    longitude: float | None = None
    station: str | None = None
    source: str | None = None
    created_at: datetime


class LabMatchUp(BaseModel):
    samples: int
    paired: int
    same_band: int
    same_band_share: float | None
    median_difference_ug_l: float | None
    window_days: int
    pairs: list[dict[str, Any]]


class ForecastLatest(BaseModel):
    session_id: UUID
    captured_at: datetime
    chla_ug_l: float
    band: str


class ForecastOwnCheck(BaseModel):
    pairs: int
    hits: int
    rate: float | None


class ForecastRead(BaseModel):
    """Persistence as the only forecast, with its measured reliability beside it."""

    latest: ForecastLatest | None
    statement: str
    check: dict[str, Any] | None
    own: ForecastOwnCheck
    window_days: list[int]
