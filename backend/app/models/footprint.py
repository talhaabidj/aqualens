"""Measured environmental footprint of one assessment (see app.green.footprint)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Column, ForeignKey, String
from sqlmodel import Field, SQLModel

from app.models.base import IDMixin, TimestampMixin


class AssessmentFootprint(IDMixin, TimestampMixin, SQLModel, table=True):
    __tablename__ = "assessment_footprints"

    session_id: UUID = Field(
        sa_column=Column(
            ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
            index=True,
        ),
    )
    co2e_g: float = Field(nullable=False, ge=0.0)  # median, for sorting and aggregation
    energy_wh: float = Field(nullable=False, ge=0.0)
    water_ml: float = Field(nullable=False, ge=0.0)
    region: str = Field(sa_column=Column(String(40), nullable=False))
    method_version: str = Field(sa_column=Column(String(20), nullable=False))
    # Full receipt: intervals, breakdown, measurement, sources (app.green.footprint.Receipt).
    receipt: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
