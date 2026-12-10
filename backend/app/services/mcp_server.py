"""AquaLens as a read-only MCP server (Model Context Protocol, Streamable HTTP, stateless JSON).

Lets an assistant (GitLab Duo in an IDE or the CLI, or any MCP client) answer questions from
AquaLens's own records instead of guessing: the water bodies, their latest assessment with its
confidence, the restatement log, the sampling plan, and this build's Earth Truth result.

Protocol: JSON-RPC 2.0 over HTTP POST (MCP 2025-06-18; 2025-03-26 and 2024-11-05 are accepted).
Implemented methods: ``initialize``, ``ping``, ``tools/list``, ``tools/call``; notifications are
acknowledged. The server keeps no session state and offers no server-to-client stream, which the
transport allows. Every tool is read-only (``readOnlyHint``): nothing here can change a score.

Tool errors are returned as results with ``isError`` (so the model can read them); protocol errors
use JSON-RPC error codes. O(rows) per call, bounded by each tool's ``limit``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlmodel import Session, select

from app.core.owner import same_owner
from app.models.restatement import Restatement
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody
from app.science import version as science_version
from app.utils.numbers import finite_or_none

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {
    "name": "aqualens",
    "title": "AquaLens water-quality records",
    "version": "1.1.0",
}
INSTRUCTIONS = (
    "AquaLens screens lakes and reservoirs from Sentinel-2 satellite imagery and publishes an "
    "advisory 0-100 water-quality risk score with a confidence. It is not a laboratory result and "
    "never certifies water as safe. Quote the numbers these tools return, with their date, "
    "confidence and science version; an 'insufficient' confidence means there is no score."
)

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = (
    -32700,
    -32600,
    -32601,
    -32602,
)


class ToolError(Exception):
    """A tool could not answer (bad argument, nothing found): returned to the model as text."""


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    title: str
    description: str
    input_schema: dict[str, Any]
    run: Callable[[Session, dict[str, Any], str], Any]

    def listing(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        }


def _limit(args: dict[str, Any], default: int, top: int) -> int:
    value = args.get("limit", default)
    if not isinstance(value, int) or not 1 <= value <= top:
        raise ToolError(f"limit must be an integer from 1 to {top}")
    return value


def _latest(
    db: Session, owner_hash: str
) -> dict[UUID, tuple[MonitoringSession, RiskAssessment | None]]:
    rows = db.exec(
        select(MonitoringSession)
        .where(
            MonitoringSession.status == SessionStatus.COMPLETE,
            MonitoringSession.owner_key_hash == owner_hash,
        )
        .order_by(MonitoringSession.created_at.desc())
    ).all()
    latest: dict[UUID, tuple[MonitoringSession, RiskAssessment | None]] = {}
    for sess in rows:
        if sess.water_body_id not in latest:
            risk = db.exec(
                select(RiskAssessment).where(RiskAssessment.session_id == sess.id)
            ).one_or_none()
            latest[sess.water_body_id] = (sess, risk)
    return latest


def _summary(sess: MonitoringSession, risk: RiskAssessment | None) -> dict[str, Any]:
    quality = sess.quality or {}
    insufficient = quality.get("level") == "insufficient"
    return {
        "assessment_id": str(sess.id),
        "scene_date": (
            sess.scene_capture_date.date().isoformat() if sess.scene_capture_date else None
        ),
        "level": None if insufficient or risk is None else risk.level.value,
        "score": None if insufficient or risk is None else round(risk.score * 100, 1),
        "confidence": quality.get("level"),
        "science_version": risk.science_version if risk else None,
    }


def list_water_bodies(db: Session, args: dict[str, Any], owner_hash: str) -> dict[str, Any]:
    drinking_only = bool(args.get("drinking_water_only", False))
    latest = _latest(db, owner_hash)
    bodies = db.exec(
        select(WaterBody)
        .where(WaterBody.owner_key_hash == owner_hash)
        .order_by(WaterBody.name)
    ).all()
    out = []
    for wb in bodies:
        if drinking_only and not wb.drinking_water_source:
            continue
        found = latest.get(wb.id)
        out.append(
            {
                "id": str(wb.id),
                "name": wb.name,
                "drinking_water_source": wb.drinking_water_source,
                "latest": _summary(*found) if found else None,
            }
        )
    return {"water_bodies": out[: _limit(args, 50, 200)]}


def _find_water_body(db: Session, ref: str, owner_hash: str) -> WaterBody:
    try:
        wb = db.get(WaterBody, UUID(ref))
        if wb and same_owner(wb.owner_key_hash, owner_hash):
            return wb
    except ValueError:
        pass
    matches = [
        w
        for w in db.exec(select(WaterBody).where(WaterBody.owner_key_hash == owner_hash)).all()
        if ref.lower() in w.name.lower()
    ]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ToolError(f"no water body matches {ref!r}; call list_water_bodies")
    names = ", ".join(sorted(w.name for w in matches)[:8])
    raise ToolError(f"{ref!r} matches several water bodies ({names}); use one name or its id")


def latest_assessment(db: Session, args: dict[str, Any], owner_hash: str) -> dict[str, Any]:
    ref = args.get("water_body")
    if not isinstance(ref, str) or not ref.strip():
        raise ToolError("water_body (a name or id) is required")
    wb = _find_water_body(db, ref.strip(), owner_hash)
    found = _latest(db, owner_hash).get(wb.id)
    if found is None:
        raise ToolError(f"{wb.name} has no completed assessment yet")
    return assessment(db, {"assessment_id": str(found[0].id)}, owner_hash)


def assessment(db: Session, args: dict[str, Any], owner_hash: str) -> dict[str, Any]:
    from app.api.v1.endpoints.sessions import (
        get_session_detail,
    )  # the public API's own view

    try:
        session_id = UUID(str(args.get("assessment_id")))
    except ValueError as exc:
        raise ToolError("assessment_id must be an assessment id (UUID)") from exc
    sess = db.get(MonitoringSession, session_id)
    if sess is None or not same_owner(sess.owner_key_hash, owner_hash):
        raise ToolError(f"no assessment {session_id}")
    d = get_session_detail(session_id, db, owner_hash)
    quality = d.quality.model_dump() if d.quality else None
    insufficient = bool(quality and quality["level"] == "insufficient")
    return {
        "assessment_id": str(d.id),
        "water_body": d.water_body.name,
        "drinking_water_source": d.water_body.drinking_water_source,
        "scene_date": (d.scene_capture_date.date().isoformat() if d.scene_capture_date else None),
        "level": None if insufficient or d.risk is None else d.risk.level,
        "score": (None if insufficient or d.risk is None else round(d.risk.score * 100, 1)),
        "urgency": d.risk.urgency if d.risk else None,
        "science_version": d.risk.science_version if d.risk else None,
        "confidence": quality,
        "indices": {
            i.name: (None if (v := finite_or_none(i.value)) is None else round(v, 4))
            for i in d.indices
        },
        "summary": d.citizen_summary.headline if d.citizen_summary else None,
        "restatements": [
            {
                "from": r.from_version,
                "to": r.to_version,
                "old_level": r.old_level,
                "new_level": r.new_level,
                "reason": r.reason,
            }
            for r in d.restatements
        ],
        "advisory": "Screening from satellite imagery, not a laboratory result.",
    }


def restatements(db: Session, args: dict[str, Any], owner_hash: str) -> dict[str, Any]:
    rows = db.exec(
        select(Restatement)
        .join(MonitoringSession, MonitoringSession.id == Restatement.session_id)
        .where(MonitoringSession.owner_key_hash == owner_hash)
        .order_by(Restatement.created_at.desc())
        .limit(_limit(args, 20, 200))
    ).all()
    return {
        "restatements": [
            {
                "assessment_id": str(r.session_id),
                "from_version": r.from_version,
                "to_version": r.to_version,
                "old_score": round(r.old_score * 100, 1),
                "new_score": round(r.new_score * 100, 1),
                "old_level": r.old_level,
                "new_level": r.new_level,
                "reason": r.reason,
                "at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


def sampling_plan(db: Session, args: dict[str, Any], owner_hash: str) -> dict[str, Any]:
    from app.services import planner

    return planner.plan(db, limit=_limit(args, 5, 50), owner_hash=owner_hash)


def verified(db: Session, args: dict[str, Any], _owner_hash: str) -> dict[str, Any]:
    from app.services import verification

    truth = verification.earth_truth_snapshot()
    return {
        "science_version": science_version.SCIENCE_VERSION,
        "earth_truth": {"status": truth["status"], "summary": truth["summary"]},
        "build": verification.build_info(),
    }


def lifecycle(db: Session, args: dict[str, Any], _owner_hash: str) -> dict[str, Any]:
    """How the service is looked after, from the daily lifecycle report (GitLab's own records)."""
    from app.services import lifecycle_status

    doc = lifecycle_status.latest()
    if doc is None:
        raise ToolError("The lifecycle report has not been built yet")
    return {
        "generated_at": doc.get("generated_at"),
        "main": doc.get("main"),
        "release": doc.get("release"),
        "production": doc.get("production"),
        "stages": doc.get("stages"),
        "inbox": doc.get("inbox"),
        "incidents": doc.get("incidents"),
    }


def _schema(
    properties: dict[str, Any] | None = None, required: list[str] | None = None
) -> dict[str, Any]:
    return {"type": "object", "properties": properties or {}, "required": required or [],
            "additionalProperties": False}  # fmt: skip


LIMIT = {"type": "integer", "minimum": 1, "description": "How many to return."}

TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool(
            "list_water_bodies",
            "Water bodies",
            "Every water body AquaLens watches, with its latest level, score, confidence and date.",
            _schema({"drinking_water_only": {"type": "boolean"}, "limit": LIMIT}),
            list_water_bodies,
        ),
        Tool(
            "latest_assessment",
            "Latest assessment of a water body",
            "The newest completed assessment of a water body (by name or id): level, score, "
            "confidence with reasons, estimated chlorophyll-a, indices and restatements.",
            _schema({"water_body": {"type": "string"}}, ["water_body"]),
            latest_assessment,
        ),
        Tool(
            "get_assessment",
            "One assessment",
            "One assessment by its id, in full.",
            _schema(
                {"assessment_id": {"type": "string", "format": "uuid"}},
                ["assessment_id"],
            ),
            assessment,
        ),
        Tool(
            "list_restatements",
            "Restatements",
            "Past assessments re-scored after a science correction, newest first, with why.",
            _schema({"limit": LIMIT}),
            restatements,
        ),
        Tool(
            "sampling_plan",
            "Where to sample first",
            "Water bodies ranked by the value of a field sample (chance the lab would disagree with "
            "the satellite, weighted for drinking-water sources), with the reason for each.",
            _schema({"limit": LIMIT}),
            sampling_plan,
        ),
        Tool(
            "verified",
            "Is the running science verified?",
            "This build's Earth Truth result on the real reference scenes, and the science version.",
            _schema(),
            verified,
        ),
        Tool(
            "lifecycle",
            "How is the service looked after?",
            "Every lifecycle stage's last run (plan, create, verify, package, secure, release, "
            "configure, monitor, govern) with its facts and links, what waits for a person, the "
            "incidents on record and whether main is green, from the daily lifecycle report.",
            _schema(),
            lifecycle,
        ),
    )
}


def _error(id_: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _result(id_: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def handle(message: Any, db: Session, owner_hash: str) -> dict[str, Any] | None:
    """One JSON-RPC message -> its response, or None for a notification."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return _error(message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST,
                      "not a JSON-RPC 2.0 request")  # fmt: skip
    method, params, id_ = (
        message["method"],
        message.get("params") or {},
        message.get("id"),
    )
    if "id" not in message:  # a notification (e.g. notifications/initialized): acknowledge
        return None
    if not isinstance(params, dict):
        return _error(id_, INVALID_PARAMS, "params must be an object")
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        return _result(id_, {"protocolVersion": version,
                             "capabilities": {"tools": {"listChanged": False}},
                             "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})  # fmt: skip
    if method == "ping":
        return _result(id_, {})
    if method == "tools/list":
        return _result(id_, {"tools": [t.listing() for t in TOOLS.values()]})
    if method == "tools/call":
        name = params.get("name", "")
        if not isinstance(name, str):
            return _error(id_, INVALID_PARAMS, "name must be a string")
        tool = TOOLS.get(name)
        if tool is None:
            return _error(id_, INVALID_PARAMS, f"unknown tool {params.get('name')!r}")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _error(id_, INVALID_PARAMS, "arguments must be an object")
        try:
            data = tool.run(db, args, owner_hash)
        except ToolError as exc:
            return _result(id_, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        text = json.dumps(data, default=str, ensure_ascii=False)
        return _result(id_, {"content": [{"type": "text", "text": text}],
                             "structuredContent": json.loads(text), "isError": False})  # fmt: skip
    return _error(id_, METHOD_NOT_FOUND, f"method {method!r} is not supported")
