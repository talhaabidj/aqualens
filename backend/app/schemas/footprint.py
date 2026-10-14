"""Public footprint receipt of one assessment."""

from __future__ import annotations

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
