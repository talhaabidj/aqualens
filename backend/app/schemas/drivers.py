"""Schemas for the physical drivers around an assessment."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel


class RainDay(BaseModel):
    day: date
    mm: float | None


class RainfallRead(BaseModel):
    end: date
    daily: list[RainDay]
    total_mm: float
    days_with_data: int
    source: str


class WaterTemperatureRead(BaseModel):
    celsius: float
    celsius_p10: float
    celsius_p90: float
    pixels: int
    scene_id: str
    platform: str
    acquired: date
    days_from_scene: int
    source: str


class LandUseRead(BaseModel):
    shares: dict[str, float]
    pressure_share: float
    land_pixels: int
    ring_m: float
    source: str


class DriverNote(BaseModel):
    driver: Literal["rainfall", "temperature", "land_use"]
    level: Literal["info", "watch"]
    text: str


class DriversRead(BaseModel):
    reference_date: date
    rainfall: RainfallRead | None
    water_temperature: WaterTemperatureRead | None
    land_use: LandUseRead | None = None
    notes: list[DriverNote]
    unavailable: dict[str, str]
