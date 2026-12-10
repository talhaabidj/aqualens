"""A laboratory chlorophyll-a measurement at a water body (app.services.lab_samples)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Column, DateTime, Float, ForeignKey, String
from sqlmodel import Field, SQLModel

from app.models.base import IDMixin, TimestampMixin


class LabSample(IDMixin, TimestampMixin, SQLModel, table=True):
    __tablename__ = "lab_samples"

    water_body_id: UUID = Field(
        sa_column=Column(
            ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    sampled_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    chla_ug_l: float = Field(sa_column=Column(Float, nullable=False))
    latitude: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    longitude: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    station: str | None = Field(default=None, sa_column=Column(String(120), nullable=True))
    source: str | None = Field(default=None, sa_column=Column(String(120), nullable=True))
