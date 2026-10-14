"""Token budget for the agents' fixed prompts: a ratchet that can only tighten.

Gemini is 95–98 % of an assessment's footprint (app.green.footprint), and every agent sends the
same system instruction and tool declarations on each turn. This module measures that fixed part
exactly as it is sent, and ``prompt_budget.json`` caps it per agent. The test suite enforces both
directions:

- a prompt may not grow past its budget (a regression must be a deliberate, reviewed budget raise);
- a prompt that shrinks well below its budget must lower the budget in the same change, so a
  saving is locked in and cannot be silently spent later.

Characters are the unit because CI has no model access; for these JSON prompts Gemini counts about
one token per 3.5–4.5 characters (measured with ``count_tokens`` when the budget was set).

Time complexity O(P) in the total prompt length; no I/O beyond reading the bundled prompt files.
"""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Any
from uuid import UUID

BUDGET_FILE = files("app.green").joinpath("prompt_budget.json")
# A prompt this far under its budget must lower the budget (keeps the ratchet tight).
SLACK = 0.05


def _tools_json(specs: list[Any]) -> str:
    """The tool declarations as sent: name, description and parameter schema per tool."""
    return json.dumps(
        [{"name": s.name, "description": s.description, "parameters": s.parameters} for s in specs],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def fixed_prompts() -> dict[str, str]:
    """Each agent's per-turn fixed prompt text: system instruction plus tool declarations."""
    from app.services.agent import analyst, field_liaison, historian, orchestrator, reporter, scout

    nil = UUID(int=0)
    return {
        "coordinator": orchestrator._serialise_system(),
        "scout": scout._serialise_system() + _tools_json(scout._tool_specs()),
        "historian": historian._serialise_system()
        + _tools_json(historian._tool_specs(db=None, water_body_id=nil, source_session_id=nil)),
        "analyst_draft": analyst._serialise(analyst._DRAFT_SYSTEM_JSON),
        "analyst_critique": analyst._serialise(analyst._CRITIQUE_SYSTEM_JSON),
        "reporter": reporter._serialise_system(),
        "field_liaison": field_liaison._serialise_system(),
    }


def measure() -> dict[str, int]:
    return {name: len(text) for name, text in fixed_prompts().items()}


def load_budget() -> dict[str, int]:
    return {k: int(v) for k, v in json.loads(BUDGET_FILE.read_text())["max_chars"].items()}


def check(measured: dict[str, int], budget: dict[str, int]) -> list[str]:
    """Human-readable problems; empty when every prompt is within a tight budget."""
    problems = []
    for name in sorted(measured.keys() | budget.keys()):
        size, cap = measured.get(name), budget.get(name)
        if cap is None:
            problems.append(f"{name}: no budget (add it to prompt_budget.json at {size} chars)")
        elif size is None:
            problems.append(f"{name}: budgeted but no longer exists (remove it)")
        elif size > cap:
            problems.append(f"{name}: {size} chars exceeds its budget of {cap} (+{size - cap})")
        elif size < cap * (1 - SLACK):
            problems.append(f"{name}: {size} chars is well under its budget of {cap}; lower it")
    return problems
