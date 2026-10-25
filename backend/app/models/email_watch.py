"""An email address watching one water body (app.services.watchlist).

Double opt-in: nothing but the confirmation email is sent until the address owner follows the
link. The emailed token confirms and unsubscribes; only its SHA-256 is stored.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.base import IDMixin, TimestampMixin


class EmailWatch(IDMixin, TimestampMixin, SQLModel, table=True):
    __tablename__ = "email_watches"
    __table_args__ = (UniqueConstraint("water_body_id", "email", name="uq_email_watch_wb_email"),)

    water_body_id: UUID = Field(
        sa_column=Column(
            ForeignKey("water_bodies.id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    email: str = Field(sa_column=Column(String(254), nullable=False))
    token_hash: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    # When the last confirmation email went out, so a repeated sign-up cannot flood an inbox.
    confirmation_sent_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    last_level: str | None = Field(default=None, sa_column=Column(String(10), nullable=True))
    # The API base the links in this address's emails point to (set at sign-up).
    api_base: str = Field(sa_column=Column(String(300), nullable=False))

    # A line of the watcher's own (app.services.watchlist.thresholds): "score" (0-100) or "chla"
    # (estimated chlorophyll-a, µg/L), the value, and whether the last look was above it.
    threshold_metric: str | None = Field(default=None, sa_column=Column(String(20), nullable=True))
    threshold_value: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    threshold_above: bool | None = Field(default=None, sa_column=Column(Boolean, nullable=True))
    # A confirmed watcher's new wish ({"metric", "value"}; a null metric means no line), applied
    # only when the link made for it is followed. The watcher's own token is left alone, so the
    # stop links in every email already sent keep working.
    pending_threshold: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    pending_token_hash: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True, index=True)
    )
