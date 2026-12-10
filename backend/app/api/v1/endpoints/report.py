"""Report download endpoint.

A PDF is rendered once per version of what it shows. The cache key is a SHA-256 over the
renderer (its code, template and logo) and every row the report reads (session, water body,
indices, risk, field evidence). An unchanged report is served from disk instead of spending
~1 s of WeasyPrint CPU again; a new template, a restatement or new evidence changes the key,
so a reader never sees a stale layout or stale numbers. The key is also the ETag, so a
browser that already holds this version gets a 304 with no body.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlmodel import Session, SQLModel, select

from app.core.database import get_session
from app.core.logging import get_logger
from app.core.owner import load_owned_session, require_owner
from app.models.evidence import FieldEvidence
from app.models.report import Report
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession
from app.models.spectral_index import SpectralIndex
from app.models.water_body import WaterBody
from app.science import version as science_version
from app.services import bloom, citizen_summary, forecast, lab_samples, report_generator
from app.services.report_generator import (
    persist_report,
    render_report_html,
    render_report_pdf,
)

LOGGER = get_logger(__name__)

router = APIRouter(prefix="/sessions/{session_id}/report", tags=["reports"])


@lru_cache(maxsize=1)
def _renderer_digest() -> str:
    """The renderer's own version: its code, template and logo, and the modules that write its
    sentences (fixed for a process). A wording change in any of them must not serve a cached PDF."""
    h = hashlib.sha256(Path(report_generator.__file__).read_bytes())
    for module in (bloom, citizen_summary, forecast, lab_samples, science_version):
        h.update(Path(module.__file__).read_bytes())
    templates = files("app.services.templates")
    for name in ("report.html.j2", "brand-logo.png"):
        h.update(templates.joinpath(name).read_bytes())
    return h.hexdigest()


def _row(row: SQLModel) -> dict[str, Any]:
    return row.model_dump()


def report_key(
    *,
    session: MonitoringSession,
    water_body: WaterBody,
    indices: list[SpectralIndex],
    risk: RiskAssessment,
    evidence: list[FieldEvidence],
) -> str:
    """SHA-256 of everything the PDF is made from: same key, same PDF."""
    inputs = {
        "renderer": _renderer_digest(),
        "session": _row(session),
        "water_body": _row(water_body),
        "indices": [_row(i) for i in indices],
        "risk": _row(risk),
        "evidence": [_row(e) for e in evidence],
    }
    blob = json.dumps(inputs, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()


def _key_file(pdf: Path) -> Path:
    return pdf.with_name(pdf.name + ".key")


@router.get("", response_class=FileResponse)
def get_report(
    session_id: UUID,
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    sess = load_owned_session(db, session_id, owner_hash)

    water_body = db.get(WaterBody, sess.water_body_id)
    if water_body is None:
        raise HTTPException(status_code=500, detail="Session has no water body")

    indices = list(
        db.exec(
            select(SpectralIndex)
            .where(SpectralIndex.session_id == sess.id)
            .order_by(SpectralIndex.name)
        ).all()
    )
    if not indices:
        raise HTTPException(status_code=404, detail="Report data is not ready yet")

    risk = db.exec(select(RiskAssessment).where(RiskAssessment.session_id == sess.id)).one_or_none()
    if risk is None:
        raise HTTPException(status_code=404, detail="Risk assessment is not ready yet")

    evidence = list(
        db.exec(
            select(FieldEvidence)
            .where(FieldEvidence.session_id == sess.id)
            .order_by(FieldEvidence.created_at.desc())
        ).all()
    )

    key = report_key(
        session=sess, water_body=water_body, indices=indices, risk=risk, evidence=evidence
    )
    etag = f'"{key}"'
    headers = {"Cache-Control": "no-cache", "ETag": etag}
    # If-None-Match may list several validators, weak ones (W/"...") or "*".
    supplied = request.headers.get("if-none-match", "")
    candidates = {t.strip().removeprefix("W/") for t in supplied.split(",")}
    if etag in candidates or "*" in candidates:
        return Response(status_code=304, headers=headers)

    report = db.exec(select(Report).where(Report.session_id == sess.id)).one_or_none()
    cached = report is not None and Path(report.file_path).exists()
    if cached and report is not None:
        key_file = _key_file(Path(report.file_path))
        cached = key_file.exists() and key_file.read_text() == key
    if not cached or report is None:
        html = render_report_html(
            session=sess,
            water_body=water_body,
            indices=indices,
            evidence=evidence,
            risk=risk,
        )
        pdf_bytes = render_report_pdf(html)
        report = persist_report(db, session=sess, pdf_bytes=pdf_bytes)
        _key_file(Path(report.file_path)).write_text(key)
        LOGGER.info("Rendered report for session %s (%d bytes)", sess.id, len(pdf_bytes))

    path = Path(report.file_path)
    if not path.exists():
        raise HTTPException(status_code=500, detail="Report file failed to write")

    date_tag = datetime.now(UTC).strftime("%Y%m%d")
    return FileResponse(
        path=path,
        media_type=report.content_type,
        filename=f"aqualens-analysis-{date_tag}.pdf",
        headers={**headers, "X-AquaLens-Report": "cached" if cached else "rendered"},
    )
