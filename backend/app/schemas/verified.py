"""Schemas for the public verification page."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.schemas.footprint import FootprintDigest
from app.schemas.restatement import RestatementRead


class InvariantCheck(BaseModel):
    name: str
    passed: bool
    value: float | None
    threshold: float | None
    detail: str
    known: bool
    reason: str | None = None


class ReferenceSite(BaseModel):
    id: str
    name: str
    kind: str
    lon: float
    lat: float
    item_id: str
    processing_baseline: str | None
    score: float | None
    level: str
    water_fraction: float | None
    invariants: list[InvariantCheck]
    regressions: list[str]


class EarthTruthSummary(BaseModel):
    sites: int
    invariant_failures: int
    new_violations: list[str]
    known_violations: list[str]
    resolved_known_violations: list[str]
    sites_with_regressions: int
    status: Literal["pass", "known", "fail"]
    exit_code: int
    passed: bool


class EarthTruthRun(BaseModel):
    status: Literal["pass", "known", "fail"]
    checked_at: str
    runtime_ms: float
    summary: EarthTruthSummary
    sites: list[ReferenceSite]
    cross_baseline: list[InvariantCheck]


class BuildInfo(BaseModel):
    version: str
    revision: str | None
    science_version: str


class DataSource(BaseModel):
    name: str
    role: str
    licence: str
    url: str


class RestatementDigest(BaseModel):
    total: int
    latest: list[RestatementRead]


class VerifiedRead(BaseModel):
    build: BuildInfo
    earth_truth: EarthTruthRun
    restatements: RestatementDigest
    footprint: FootprintDigest | None = None
    sources: list[DataSource]
