"""Reuse an explanation when nothing it explains has changed (deterministic-first, M1).

The score is deterministic; the narrative around it is the only part that costs Gemini calls.
When a new assessment of the same water body sees the same scene and produces the same score,
contributors, index statistics and field evidence under the same science version, the
explanation of the earlier assessment still describes it exactly. We then reuse it and make no
model call, and the risk row records which assessment the explanation came from.

Only genuine model explanations are reused: never the offline narrator, and never an agent run
in which any agent failed (its narrative may be a fallback). Any change to the inputs gives a
new key, so a new image, new evidence or a science fix always gets a fresh explanation.

Time complexity O(I + E) to hash I indices and E evidence rows; the lookup is one indexed query.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from functools import cache
from importlib import resources
from typing import Any

from sqlmodel import Session, select

from app.models.agent_trace import AgentTrace
from app.models.evidence import FieldEvidence
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession, SessionStatus
from app.science import version as science_version
from app.services.indices import IndexAggregate
from app.services.risk_model import RiskScore

# Bump when the explanation's inputs change shape, so older explanations stop matching. Prompt
# changes need no bump: their fingerprint is part of the key.
KEY_VERSION = 1
_PROMPT_PACKAGES = ("app.services.agent.prompts", "app.services.prompts")
# How many earlier matches to inspect before giving up (newest first).
_CANDIDATES = 5


def _num(value: float | None) -> float | None:
    """Round to 6 significant digits so float noise from re-reading a scene cannot break a match."""
    return None if value is None else float(f"{value:.6g}")


@cache
def prompts_fingerprint() -> str:
    """SHA-256 of every prompt file the explanation is written with (agents and narrator).

    A better prompt only helps if it is used: without this, an assessment of an unchanged scene
    kept reusing text written under the old prompt until a new photo arrived (QA doc 28).
    """
    h = hashlib.sha256()
    for package in _PROMPT_PACKAGES:
        for entry in sorted(resources.files(package).iterdir(), key=lambda e: e.name):
            if entry.name.endswith(".json"):
                h.update(entry.name.encode())
                h.update(b"\x00")
                h.update(entry.read_bytes())
    return h.hexdigest()


def explanation_key(
    sess: MonitoringSession,
    indices: Iterable[IndexAggregate],
    evidence: Iterable[FieldEvidence],
    score: RiskScore,
    *,
    mode: str,
) -> str:
    """SHA-256 of everything the explanation is written from, in canonical JSON."""
    payload: dict[str, Any] = {
        "v": KEY_VERSION,
        "mode": mode,
        "science": science_version.SCIENCE_VERSION,
        "prompts": prompts_fingerprint(),
        "water_body": str(sess.water_body_id),
        "scene": sess.scene_id,
        "aoi": sess.aoi_type.value if sess.aoi_type else None,
        "water_fraction": _num(sess.water_fraction),
        "score": [
            _num(score.score),
            str(score.level),
            str(score.urgency),
            {k: _num(v) for k, v in sorted(score.contributors.items())},
        ],
        "indices": sorted(
            [
                str(i.name),
                _num(i.value),
                _num(i.min_value),
                _num(i.max_value),
                _num(i.stddev),
                i.sample_count,
            ]
            for i in indices
        ),
        "evidence": sorted(
            json.dumps(
                e.model_dump(exclude={"id", "session_id", "created_at", "updated_at"}),
                sort_keys=True,
                default=str,
            )
            for e in evidence
        ),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _clean_agent_run(db: Session, risk: RiskAssessment) -> bool:
    if risk.agent_trace_id is None:
        return True
    trace = db.get(AgentTrace, risk.agent_trace_id)
    return trace is not None and not any(run.get("error") for run in trace.agent_runs or [])


def find_reusable(db: Session, sess: MonitoringSession, key: str) -> RiskAssessment | None:
    """Newest completed assessment with the same key whose explanation came from the model."""
    rows = db.exec(
        select(RiskAssessment)
        .join(MonitoringSession, MonitoringSession.id == RiskAssessment.session_id)
        .where(
            RiskAssessment.explanation_key == key,
            RiskAssessment.session_id != sess.id,
            RiskAssessment.explanation_from.is_(None),  # reuse originals, not copies of copies
            RiskAssessment.model_id.startswith("gemini"),
            MonitoringSession.status == SessionStatus.COMPLETE,
        )
        .order_by(RiskAssessment.created_at.desc())
        .limit(_CANDIDATES)
    ).all()
    return next((r for r in rows if _clean_agent_run(db, r)), None)
