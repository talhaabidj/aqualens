"""A browser push subscription watching one water body (app.services.watchlist)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import Column, ForeignKey, String, UniqueConstraint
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
