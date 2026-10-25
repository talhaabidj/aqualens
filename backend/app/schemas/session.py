"""Monitoring session schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.session import AOIType, SessionStatus
from app.schemas.evidence import EvidenceRead
from app.schemas.footprint import FootprintRead
from app.schemas.indices import SpectralIndexRead
from app.schemas.restatement import RestatementRead
from app.schemas.risk import RiskAssessmentRead
from app.schemas.text import Line, Prose
from app.schemas.water_body import GeoJSONPolygon, WaterBodyRead
from app.utils.scene_image import SceneImage


class SessionCreate(BaseModel):
    """Create a new monitoring session.

    Provide either ``water_body_id`` (use an existing record) or
    ``new_water_body`` (create one on the fly from the AOI polygon
    the wizard built from a place search, coordinate input, or
    map click).
    """

    water_body_id: UUID | None = None
    new_water_body: NewWaterBody | None = None
    start_date: date | None = None
    end_date: date | None = None
    max_cloud_cover: float = Field(default=30.0, ge=0.0, le=100.0)
    # When the newest scene the catalogue offers for this window has already been assessed for
    # this water body, the API answers 200 with that assessment instead of running it again
    # (header ``X-AquaLens-Reused: scene``). ``force`` runs anyway.
    force: bool = False

    @model_validator(mode="after")
    def _exactly_one_source(self) -> SessionCreate:
        if (self.water_body_id is None) == (self.new_water_body is None):
            raise ValueError("Provide exactly one of water_body_id or new_water_body.")
        return self


class NewWaterBody(BaseModel):
    name: Line = Field(..., min_length=1, max_length=160)
    description: Prose | None = Field(default=None, max_length=1000)
    geometry: GeoJSONPolygon
    source: Line = Field(default="user_drawn", max_length=80)
    drinking_water_source: bool = False


SessionCreate.model_rebuild()


class SessionStatusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: SessionStatus
    status_message: str | None
    updated_at: datetime


class RestatementBrief(BaseModel):
    """The newest restatement of an assessment, for lists: a science fix moved its public result."""

    from_version: str
    to_version: str
    old_score: float
    old_level: str
    new_level: str
    at: datetime


class SessionListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    water_body_id: UUID
    water_body_name: str
    water_body_latitude: float | None = None
    water_body_longitude: float | None = None
    start_date: date
    end_date: date
    status: SessionStatus
    risk_level: str | None
    risk_score: float | None
    confidence: str | None = None
    """high | medium | low | insufficient (too little clear water to score); None before 2026-10."""
    scene_capture_date: datetime | None
    scene_cloud_cover: float | None = None
    """Cloud over the whole Sentinel-2 tile (%), as the catalogue reports it; None without a scene."""
    # True-colour picture of the water from the scene used (app.utils.scene_image); None without one.
    scene_image: SceneImage | None = None
    # The newest restatement, when a science fix moved this assessment's published result.
    restated: RestatementBrief | None = None
    created_at: datetime
    updated_at: datetime


class CitizenCitationRead(BaseModel):
    title: str | None = None
    uri: str
    published_at: str | None = None


class CitizenActivityRead(BaseModel):
    """What a reading means for one everyday use of the water."""

    key: Literal["swim", "pets", "fish", "drink"]
    label: str
    verdict: Literal["ok", "care", "avoid", "treat"]
    text: str


class CitizenSummaryRead(BaseModel):
    """Mirror of :class:`app.services.citizen_summary.CitizenSummary`
    expressed via Pydantic so FastAPI emits the type in the OpenAPI schema."""

    tone: Literal["safe", "caution", "avoid", "not_water", "unknown"]
    headline: str
    bottom_line: str
    safety_for_humans: str
    safety_for_pets_and_kids: str
    what_we_could_not_check: str
    citations: list[CitizenCitationRead] = Field(default_factory=list)
    activities: list[CitizenActivityRead] = Field(default_factory=list)


class ConfidenceRead(BaseModel):
    """How well the satellite saw the water (app.services.confidence); never part of the score."""

    level: Literal["high", "medium", "low", "insufficient"]
    reasons: list[str] = Field(default_factory=list)
    water_pixels: int = 0
    scored_pixels: int = 0
    water_fraction: float = 0.0
    cloud_fraction: float | None = None
    swir_water_p50: float | None = None
    hazard_ci: list[float] | None = None
    """90 % interval of the satellite hazard (0-1), before field evidence."""
    chla_ug_l: float | None = None
    """Experimental chlorophyll-a estimate (Mishra & Mishra 2012), µg/L."""


class BloomRead(BaseModel):
    """The bloom extent of an assessment and its per-pixel map (app.services.bloom)."""

    pixels: int
    share_above_12: float
    share_above_24: float
    png_url: str | None = None
    bbox: list[float] | None = None


class SessionDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    water_body: WaterBodyRead
    start_date: date
    end_date: date
    max_cloud_cover: float
    status: SessionStatus
    status_message: str | None
    scene_id: str | None
    scene_capture_date: datetime | None
    scene_cloud_cover: float | None
    scene_provider: str | None
    scene_thumbnail_url: str | None
    scene_image: SceneImage | None = None
    scene_metadata: dict[str, Any] | None
    water_fraction: float | None = None
    aoi_type: AOIType | None = None
    quality: ConfidenceRead | None = None
    # Where the algae is: shares of scored water at or above WHO alert levels 1 and 2, and the
    # map laid over the satellite picture (None until the pipeline finishes, or without water).
    bloom: BloomRead | None = None
    indices: list[SpectralIndexRead] = Field(default_factory=list)
    evidence: list[EvidenceRead] = Field(default_factory=list)
    risk: RiskAssessmentRead | None = None
    # Plain-English verdict rendered on the session page and PDF.
    # Produced by Reporter when available, otherwise computed
    # deterministically from risk + AOI + evidence
    # (see app/services/citizen_summary.py).
    citizen_summary: CitizenSummaryRead | None = None
    report_id: UUID | None = None
    # Corrections of this assessment after science changes, newest first.
    restatements: list[RestatementRead] = Field(default_factory=list)
    # Measured carbon, energy and water of this assessment (None until the pipeline finishes).
    footprint: FootprintRead | None = None
    created_at: datetime
    updated_at: datetime
