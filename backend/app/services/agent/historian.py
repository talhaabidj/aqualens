"""Historian agent — context briefing for the Analyst.

Deterministic first: the session history, per-index linear trends with a Mann-Kendall
significance test, and recent persistent notes are computed exactly in code
(:func:`history_tools.historian_context`) and handed to Gemini in one compact block. The model
then does what needs judgement:

- **Function calling** for semantic memory recall and for writing a persistent note.
- **Google Search grounding** for live regional water-quality news with real citations.
- **URL Context** to read the top article when it is specifically about this water body.

Precomputing replaced up to eight tool round trips, each of which re-sent the whole
conversation (measured: 52.8k input tokens per run before, see the footprint receipt).

The agent also writes one short note back into ``agent_memory`` so future Historian runs for
the same water body already know what we learned today.
"""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field
from sqlmodel import Session

from app.core.logging import get_logger
from app.models import WaterBody
from app.services.agent.gemini_runtime import (
    NATIVE_TOOL_GOOGLE_SEARCH,
    NATIVE_TOOL_URL_CONTEXT,
    ToolSpec,
    run_tool_loop,
    to_json,
)
from app.services.agent.tools import history_tools, memory_tools
from app.services.agent.trace import AgentTraceBuilder

LOGGER = get_logger(__name__)

HISTORIAN_NAME = "historian"
# Context is precomputed, so the loop only needs: optional semantic recall or search, an
# optional note, and the answer.
HISTORIAN_MAX_TURNS = 4


# ----------------------------------------------------------------------
# Output schema
# ----------------------------------------------------------------------


class TrendSummary(BaseModel):
    metric: str
    slope_per_day: float | None = None
    mann_kendall_p: float | None = None
    summary: str


class RecalledNote(BaseModel):
    kind: str
    note: str
    confidence: float
    created_at: str | None = None


class GroundedFinding(BaseModel):
    claim: str | None = None
    title: str | None = None
    uri: str | None = None
    published_at: str | None = None
    snippet: str | None = None


class PersistentNoteSummary(BaseModel):
    kind: str
    note: str
    confidence: float


class HistorianBriefing(BaseModel):
    """The Historian's final structured output."""

    trend: TrendSummary | None = None
    recalled_notes: list[RecalledNote] = Field(default_factory=list)
    grounded_findings: list[GroundedFinding] = Field(default_factory=list)
    new_persistent_notes_written: list[PersistentNoteSummary] = Field(default_factory=list)
    briefing_text: str


# ----------------------------------------------------------------------
# Prompt
# ----------------------------------------------------------------------


_SYSTEM_INSTRUCTION_JSON: dict[str, Any] = json.loads(
    files("app.services.agent.prompts").joinpath("historian.json").read_text(encoding="utf-8")
)


def _serialise_system() -> str:
    return json.dumps(_SYSTEM_INSTRUCTION_JSON, ensure_ascii=False, separators=(",", ":"))


# ----------------------------------------------------------------------
# Tool specs (closed over the per-run DB session + IDs)
# ----------------------------------------------------------------------


def _tool_specs(*, db: Session, water_body_id: UUID, source_session_id: UUID) -> list[ToolSpec]:
    def t_semantic(**kw: Any) -> dict[str, Any]:
        return memory_tools.semantic_recall_notes(
            db=db,
            water_body_id=water_body_id,
            query=str(kw.get("query", "")),
            top_k=int(kw.get("top_k", 5)),
        )

    def t_write_note(**kw: Any) -> dict[str, Any]:
        kind = kw.get("kind") or "observation"
        return memory_tools.write_persistent_note(
            db=db,
            water_body_id=water_body_id,
            source_session_id=source_session_id,
            kind=kind,
            note=str(kw.get("note", "")),
            confidence=float(kw.get("confidence", 0.5)),
        )

    return [
        ToolSpec(
            name="semantic_recall_notes",
            description=(
                "Like recall_persistent_notes but ranks by semantic similarity to a "
                "free-text query (uses gemini-embedding-2)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer"},
                },
                "required": ["query"],
            },
            handler=t_semantic,
        ),
        ToolSpec(
            name="write_persistent_note",
            description=(
                "Persist one short observation (<=500 chars) about this water body so "
                "the next Historian run sees it. Reserve for non-obvious observations "
                "that wouldn't be re-derived from the indices."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": [
                            "observation",
                            "escalation",
                            "false_alarm",
                            "evidence_pattern",
                        ],
                    },
                    "note": {"type": "string", "maxLength": 500},
                    "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                },
                "required": ["kind", "note", "confidence"],
            },
            handler=t_write_note,
        ),
    ]


# ----------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------


def run_historian(
    *,
    builder: AgentTraceBuilder,
    db: Session,
    water_body: WaterBody,
    source_session_id: UUID,
    current_indices: list[dict[str, Any]],
    scene_capture_date: str | None,
    aoi_type: str | None,
    place_hint: str | None = None,
    max_turns: int = HISTORIAN_MAX_TURNS,
) -> HistorianBriefing:
    """Run the Historian and return its briefing.

    The caller wraps this in ``trace.record_agent("historian")`` so all
    tool calls + Gemini-native tool extras (citations, code-execution
    output) get captured.
    """
    user_payload = {
        "water_body": {
            "id": str(water_body.id),
            "name": water_body.name,
            "centroid": water_body.centroid,
            "area_km2": water_body.area_km2,
        },
        "current_session": {
            "session_id": str(source_session_id),
            "scene_capture_date": scene_capture_date,
            "indices": current_indices,
        },
        "aoi_type": aoi_type,
        "place_hint": place_hint,
    }

    # Deterministic first: history, trends (with Mann-Kendall significance) and recalled notes
    # are computed exactly in code instead of through model round trips.
    user_payload["context"] = history_tools.historian_context(
        db=db,
        water_body_id=water_body.id,
        metrics=sorted({str(i.get("name")) for i in current_indices if i.get("name")}),
    )
    specs = _tool_specs(
        db=db,
        water_body_id=water_body.id,
        source_session_id=source_session_id,
    )

    result = run_tool_loop(
        builder=builder,
        system_instruction=_serialise_system(),
        user_message=to_json(user_payload),
        tools=specs,
        response_schema=HistorianBriefing,
        max_turns=max_turns,
        temperature=0.25,
        gemini_native_tools=[NATIVE_TOOL_GOOGLE_SEARCH, NATIVE_TOOL_URL_CONTEXT],
    )

    if isinstance(result.parsed, HistorianBriefing):
        briefing = result.parsed
    else:
        briefing = _fallback_briefing(len(user_payload["context"]["history"]))
        # A degraded run: recorded as such so its explanation is never offered for reuse
        # (app.services.explanation_cache only reuses assessments whose agents all succeeded).
        builder.fail("no structured briefing; fallback text used")

    # Surface grounding citations and code-execution output into the
    # builder's outputs so the trace UI can render them next to the
    # briefing without the Analyst having to echo them back.
    outputs: dict[str, Any] = briefing.model_dump()
    outputs["extras"] = result.extras
    builder.set_outputs(outputs)
    return briefing


def _fallback_briefing(prior_sessions: int) -> HistorianBriefing:
    """Salvage a briefing when the Historian failed to emit schema-valid JSON."""
    text = (
        f"Historian fallback: {prior_sessions} prior session(s) found for this water body, "
        "no structured briefing was produced. Analyst should rely on the "
        "current-session indices alone."
    )
    return HistorianBriefing(trend=None, briefing_text=text)


__all__ = [
    "HISTORIAN_NAME",
    "GroundedFinding",
    "HistorianBriefing",
    "PersistentNoteSummary",
    "RecalledNote",
    "TrendSummary",
    "run_historian",
]
