"""API key management (operator only)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.text import Line


class ApiKeyCreate(BaseModel):
    organisation: Line = Field(min_length=2, max_length=120)
    assessments_per_hour: int = Field(default=60, ge=1, le=10_000)


class ApiKeyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organisation: str
    key_prefix: str
    assessments_per_hour: int
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiKeyIssued(ApiKeyRead):
    key: str
    """The full key. Shown only in this response; AquaLens stores a hash."""
