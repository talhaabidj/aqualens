"""Public restatement of a past risk assessment.

When a science change moves scores, AquaLens re-scores past assessments from
the same Sentinel-2 scene with the new science and records, per assessment,
what changed and why. The original values are kept here; the risk row is
updated to the new science. Restatements are shown publicly on the session
page and in the API, so nobody keeps acting on a superseded number silently.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import Column, ForeignKey, String
from sqlmodel import Field, SQLModel

from app.models.base import IDMixin, TimestampMixin


class Restatement(IDMixin, TimestampMixin, SQLModel, table=True):
    __tablename__ = "restatements"

    session_id: UUID = Field(
        sa_column=Column(
            ForeignKey("monitoring_sessions.id", ondelete="CASCADE"), nullable=False, index=True
        ),
    )
    from_version: str = Field(sa_column=Column(String(20), nullable=False))
    to_version: str = Field(sa_column=Column(String(20), nullable=False))
    old_score: float = Field(nullable=False, ge=0.0, le=1.0)
    new_score: float = Field(nullable=False, ge=0.0, le=1.0)
    old_level: str = Field(sa_column=Column(String(20), nullable=False))
    new_level: str = Field(sa_column=Column(String(20), nullable=False))
    reason: str = Field(sa_column=Column(String(1000), nullable=False))
    release_url: str | None = Field(default=None, sa_column=Column(String(500)))
    scene_id: str | None = Field(default=None, sa_column=Column(String(120)))

    @property
    def level_changed(self) -> bool:
        return self.old_level != self.new_level
