"""An organisation's API key: its own assessment quota instead of the anonymous per-IP limit.

Only a SHA-256 hash of the key is stored; the key itself is shown once, when it is created.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, DateTime, String
from sqlmodel import Field, SQLModel

from app.models.base import IDMixin, TimestampMixin


class ApiKey(IDMixin, TimestampMixin, SQLModel, table=True):
    __tablename__ = "api_keys"

    organisation: str = Field(sa_column=Column(String(120), nullable=False))
    key_prefix: str = Field(sa_column=Column(String(16), nullable=False))
    key_hash: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    assessments_per_hour: int = Field(default=60, ge=1, le=10_000)
    last_used_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
    revoked_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
