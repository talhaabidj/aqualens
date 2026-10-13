"""Public restatement records (API)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class RestatementRead(BaseModel):
    """A past assessment that was re-scored after a science change."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    from_version: str
    to_version: str
    old_score: float
    new_score: float
    old_level: str
    new_level: str
    reason: str
    release_url: str | None = None
    scene_id: str | None = None
    created_at: datetime
