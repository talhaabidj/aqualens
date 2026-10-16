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
    status: Literal["pass", "known", "moved", "fail"]
    exit_code: int
    passed: bool


class EarthTruthRun(BaseModel):
    status: Literal["pass", "known", "moved", "fail"]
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


class ChlaEstimate(BaseModel):
    median_abs_error_ug_l: float
    median_bias_ug_l: float
    who_band_agreement: float


class RiskLevelTruth(BaseModel):
    """The public risk level against the lab's WHO band: the alerts it catches and its false alarms."""

    who_band_agreement: float
    alert_level_1_or_above: int
    of_those_flagged_medium_or_high: int
    below_alert_level_1: int
    of_those_flagged_medium_or_high_anyway: int
    alert_precision: float | None = None
    alert_recall: float | None = None


class LabTruthBlock(BaseModel):
    n: int
    spearman_rho: float | None = None
    ci95: list[float] | None = None
    chla_estimate: ChlaEstimate | None = None
    risk_level: RiskLevelTruth | None = None
    microcystin_at_or_above_epa: int
    of_those_flagged_medium_or_high: int


class PlannerCalibration(BaseModel):
    """The sampling planner's uncertainty, measured (app.science.planner_calibration)."""

    sigma_at_look_points: float
    drift_points_per_day: float
    look_n: int
    lab_pairs: int
    component: str
    limits: str


class LabTruth(BaseModel):
    """AquaLens vs NOAA water samples analysed in a lab (app.science.noaa)."""

    overall: LabTruthBlock
    by_era: dict[str, LabTruthBlock]
    epa_microcystin_ug_l: float
    first_sample: str
    last_sample: str
    planner_calibration: PlannerCalibration | None = None


class VerifiedRead(BaseModel):
    build: BuildInfo
    earth_truth: EarthTruthRun
    restatements: RestatementDigest
    footprint: FootprintDigest | None = None
    lab_truth: LabTruth | None = None
    sources: list[DataSource]
