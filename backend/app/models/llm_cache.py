"""A model response stored for reuse by an identical request (app.services.agent.response_cache)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column, DateTime, String
from sqlmodel import Field, SQLModel

from app.models.base import IDMixin, TimestampMixin


class LlmResponseCache(IDMixin, TimestampMixin, SQLModel, table=True):
    __tablename__ = "llm_response_cache"

    # SHA-256 of the full request: model, system instruction, user message, schema.
    key: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    agent: str = Field(sa_column=Column(String(40), nullable=False))
    model: str = Field(sa_column=Column(String(80), nullable=False))
    response: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    # What the original call cost, so a hit can report what it saved.
    tokens_in: int = Field(default=0, nullable=False)
    tokens_out: int = Field(default=0, nullable=False)
    hits: int = Field(default=0, nullable=False)
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
