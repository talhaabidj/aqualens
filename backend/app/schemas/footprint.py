"""Public footprint receipt of one assessment."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class IntervalRead(BaseModel):
    median: float
    p5: float
    p95: float


class FootprintRead(BaseModel):
    co2e_g: IntervalRead
    energy_wh: IntervalRead
    water_ml: IntervalRead
    compute_co2e_g: float
    llm_co2e_g: float
    embodied_co2e_g: float
    llm_calls: int
    llm_tokens: int | None
    cpu_seconds: float
    wall_seconds: float
    region: str
    grid_g_per_kwh: float
    method: str
    method_version: str
    sources: list[str]


class FootprintPoint(BaseModel):
    at: datetime
    co2e_g: float
    llm_calls: int
    llm_tokens: int | None


class FootprintDigest(BaseModel):
    """Service-wide footprint: totals over every receipt, typical values over the recent window."""

    assessments: int
    total_co2e_g: float
    total_energy_wh: float
    total_water_ml: float
    window: int
    median_co2e_g: float
    p10_co2e_g: float
    p90_co2e_g: float
    median_energy_wh: float
    median_water_ml: float
    median_llm_tokens: int | None
    llm_share: float
    region: str
    grid_g_per_kwh: float
    method: str
    method_version: str
    recent: list[FootprintPoint]
