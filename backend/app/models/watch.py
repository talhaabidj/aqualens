"""A browser push subscription watching one water body (app.services.watchlist)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import Boolean, Column, Float, ForeignKey, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.base import IDMixin, TimestampMixin


class WatchSubscription(IDMixin, TimestampMixin, SQLModel, table=True):
    __tablename__ = "watch_subscriptions"
    __table_args__ = (UniqueConstraint("water_body_id", "endpoint", name="uq_watch_wb_endpoint"),)

    water_body_id: UUID = Field(
        sa_column=Column(
            ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    # Only what the browser's push service needs: no account, email or location.
    endpoint: str = Field(sa_column=Column(String(1000), nullable=False))
    p256dh: str = Field(sa_column=Column(String(200), nullable=False))
    auth: str = Field(sa_column=Column(String(100), nullable=False))
    # Risk level last announced to this subscription; an alert goes out when it changes.
    last_level: str | None = Field(default=None, sa_column=Column(String(10), nullable=True))

    # A line of the watcher's own (app.services.watchlist.thresholds): "score" (0-100) or "chla"
    # (estimated chlorophyll-a, µg/L), the value, and whether the last look was above it.
    threshold_metric: str | None = Field(default=None, sa_column=Column(String(20), nullable=True))
    threshold_value: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    threshold_above: bool | None = Field(default=None, sa_column=Column(Boolean, nullable=True))
