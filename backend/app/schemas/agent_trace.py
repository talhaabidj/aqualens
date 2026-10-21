"""Response DTOs for the agent-trace API endpoint."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TraceSuperseded(BaseModel):
    """A restatement changed the result after the agents wrote this trace (scores on 0-100)."""

    from_version: str
    to_version: str
    old_score: float
    new_score: float
    old_level: str
    new_level: str
    restated_at: datetime


class AgentTraceRead(BaseModel):
    """JSON shape returned by ``GET /sessions/{id}/trace``."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    coordinator_plan: dict[str, Any]
    agent_runs: list[dict[str, Any]]
    total_tokens_in: int
    total_tokens_out: int
    total_latency_ms: int
    gemini_model: str
    created_at: datetime
    updated_at: datetime
    # The trace is the record of what the agents did, so it is never rewritten; when a later
    # restatement changed the result, this says which result the agents were writing about.
    superseded: TraceSuperseded | None = None


__all__ = ["AgentTraceRead", "TraceSuperseded"]
