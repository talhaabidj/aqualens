"""Public evidence that the running science is correct: Earth Truth, restatements, footprint,
the approval ledger of each release, sources."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy import func
from sqlmodel import Session, select

from app.api.v1.endpoints import health
from app.core.database import get_session
from app.green.digest import footprint_digest
from app.models.restatement import Restatement
from app.schemas.restatement import RestatementRead
from app.schemas.verified import LedgerRead, LifecycleRead, LiveRead, VerifiedRead
from app.services import ledgers, lifecycle_status, upstream_status, verification

router = APIRouter(prefix="/verified", tags=["verification"])


@router.get("", response_model=VerifiedRead)
def verified(response: Response, db: Session = Depends(get_session)) -> VerifiedRead:
    """Earth Truth result of *this* build on real reference scenes, the restatement log and
    the measured footprint of the assessments this service has run."""
    total = db.exec(select(func.count()).select_from(Restatement)).one()
    latest = db.exec(select(Restatement).order_by(Restatement.created_at.desc()).limit(5)).all()
    # Deterministic per build; a short shared cache keeps the restatement count fresh.
    response.headers["Cache-Control"] = "public, max-age=300"
    earth_truth, lab_truth, out_of_sample = verification.snapshots()
    return VerifiedRead.model_validate(
        {
            "build": verification.build_info(),
            "earth_truth": earth_truth,
            "restatements": {
                "total": total,
                "latest": [RestatementRead.model_validate(r) for r in latest],
            },
            "footprint": footprint_digest(db),
            "lab_truth": lab_truth,
            "lab_truth_out_of_sample": out_of_sample,
            "approvals": ledgers.summaries(),
            "sources": list(verification.DATA_SOURCES),
        }
    )


@router.get("/live", response_model=LiveRead)
def live(response: Response, db: Session = Depends(get_session)) -> LiveRead:
    """The service watching itself: today's Upstream Watch on live Sentinel-2 scenes, this
    week's assessments against the week before, and whether the Gemini models are still served.
    The same checks the daily production check runs."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return LiveRead.model_validate(
        {
            "upstream": upstream_status.latest(),
            "science": health.cached_science(db),
            "models": health.cached_models(),
        }
    )


@router.get("/lifecycle", response_model=LifecycleRead)
def lifecycle(response: Response) -> LifecycleRead:
    """How this service is looked after after the code is written: each lifecycle stage's last
    run, what waits for a person, the incidents on record and the pipelines' footprint, from the
    daily ``lifecycle-report`` job (GitLab's own records; cached an hour). 503 until the first
    report has been built."""
    doc = lifecycle_status.latest()
    short = {"Cache-Control": "public, max-age=60"}
    if doc is None:
        raise HTTPException(
            status_code=503, detail="The lifecycle report has not been built yet", headers=short
        )
    try:
        read = LifecycleRead.model_validate(doc)
    except ValidationError:
        # A report of another shape (an older or newer builder) is not served half-right: the
        # same answer as no report, with the short cache, so the next good build shows.
        raise HTTPException(
            status_code=503,
            detail="The lifecycle report could not be read in this build",
            headers=short,
        ) from None
    response.headers["Cache-Control"] = "public, max-age=300"
    return read


@router.get("/releases/{version}", response_model=LedgerRead)
def release_ledger(version: str, request: Request, response: Response) -> LedgerRead | Response:
    """Every decision a person made and every step an agent took for one release, each with the
    GitLab object it was read from and a SHA-256 chained to the one before."""
    doc = ledgers.ledger(version)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"No approval ledger for {version}")
    etag = f'"{doc["head"][:32]}"'
    # A ledger changes only with a new build; the head hash covers every entry.
    headers = {"ETag": etag, "Cache-Control": "public, max-age=3600"}
    # If-None-Match may list several validators, weak ones (W/"...") or "*".
    supplied = request.headers.get("if-none-match", "")
    candidates = {t.strip().removeprefix("W/") for t in supplied.split(",")}
    if etag in candidates or "*" in candidates:
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    summary = next(s for s in ledgers.summaries() if s["version"] == doc["version"])
    return LedgerRead.model_validate(
        {
            **summary,
            "science_owners": doc["science_owners"],
            "links": doc["links"],
            "entries": doc["entries"],
        }
    )
