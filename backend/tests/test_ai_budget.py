"""The daily Gemini budget for public runs: visitors can always try AquaLens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlmodel import Session, select

from app.api.v1.endpoints import health
from app.core import config as config_module
from app.core.database import get_engine
from app.models.footprint import AssessmentFootprint
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession
from app.services import ai_budget, reasoning
from app.services.pipeline import BUDGET_NARRATOR, rescore_with_new_evidence, run_full
from tests.test_pipeline import _seed_session, _seed_water_body


@pytest.fixture()
def budget(monkeypatch):
    def apply(calls_per_day: int) -> None:
        monkeypatch.setenv("AQUALENS_GEMINI_CALLS_PER_DAY", str(calls_per_day))
        config_module.get_settings.cache_clear()
        health._CACHE.pop("ai-budget", None)

    yield apply
    config_module.get_settings.cache_clear()
    health._CACHE.pop("ai-budget", None)


def _spent(polygon, calls: int, when: datetime | None = None) -> None:
    """A finished run that made ``calls`` Gemini calls."""
    with Session(get_engine()) as db:
        sess = _seed_session(db, _seed_water_body(db, polygon))
        row = AssessmentFootprint(
            session_id=sess.id, co2e_g=0.1, energy_wh=0.1, water_ml=0.1, region="test",
            method_version="1", receipt={"llm_calls": calls},
        )  # fmt: skip
        if when is not None:
            row.created_at = when
        db.add(row)
        db.commit()


def test_without_a_budget_every_run_may_call_gemini(db_engine, sample_polygon, budget):
    budget(0)
    _spent(sample_polygon, 10_000)
    with Session(get_engine()) as db:
        assert ai_budget.allows(db, None)


def test_public_runs_stop_at_the_budget_but_the_operator_and_organisations_do_not(
    db_engine, sample_polygon, budget
):
    budget(20)
    _spent(sample_polygon, 12)
    _spent(sample_polygon, 50, when=datetime.now(UTC) - timedelta(days=1))  # yesterday: not counted
    with Session(get_engine()) as db:
        assert ai_budget.calls_today(db) == 12
        assert ai_budget.allows(db, None)  # 12 + 8 = 20
    _spent(sample_polygon, 1)
    with Session(get_engine()) as db:
        assert not ai_budget.allows(db, None)  # 13 + 8 > 20
        assert ai_budget.allows(db, "operator") and ai_budget.allows(db, "organisation")


def test_the_budget_state_is_public_as_counts_only(client, db_engine, sample_polygon, budget):
    budget(20)
    _spent(sample_polygon, 15)
    body = client.get("/api/v1/health/ai-budget").json()
    assert body["calls_per_day"] == 20 and body["calls_today"] == 15
    assert body["ai_explanation_available"] is False
    resets = datetime.fromisoformat(body["resets_at"])
    assert resets.astimezone(ai_budget.QUOTA_DAY).hour == 0  # Google's midnight, Pacific time


def test_a_run_past_the_budget_is_scored_and_explained_without_any_model_call(
    db_engine, sample_polygon, budget, monkeypatch
):
    budget(8)
    _spent(sample_polygon, 1)  # 1 + 8 > 8
    settings = config_module.get_settings()
    monkeypatch.setattr(settings, "aqualens_fake_gemini", False)
    monkeypatch.setattr(type(settings), "gemini_api_keys", property(lambda self: ["key"]))

    def no_model(**_):
        raise AssertionError("Gemini was called past the budget")

    monkeypatch.setattr(reasoning, "generate_reasoning", no_model)
    with Session(get_engine()) as db:
        sess = _seed_session(db, _seed_water_body(db, sample_polygon))
        session_id = sess.id
    run_full(session_id)
    with Session(get_engine()) as db:
        risk = db.exec(select(RiskAssessment).where(RiskAssessment.session_id == session_id)).one()
        assert risk.model_id == BUDGET_NARRATOR and risk.score is not None and risk.reasoning
        assert db.get(MonitoringSession, session_id).status.value == "complete"


def test_a_run_records_who_started_it(client, sample_polygon, monkeypatch):
    monkeypatch.setenv("AQUALENS_ADMIN_TOKEN", "op")
    config_module.get_settings.cache_clear()
    body = {"new_water_body": {"name": "Lake", "geometry": sample_polygon}}
    anonymous = client.post("/api/v1/sessions", json=body).json()["id"]
    operator = client.post(
        "/api/v1/sessions", json=body, headers={"Authorization": "Bearer op"}
    ).json()["id"]
    with Session(get_engine()) as db:
        assert db.get(MonitoringSession, UUID(anonymous)).requested_by is None
        assert db.get(MonitoringSession, UUID(operator)).requested_by == "operator"
    config_module.get_settings.cache_clear()


def _real_model(monkeypatch) -> list[int]:
    """Pretend a Gemini key is configured; count the (stubbed) narrative calls."""
    settings = config_module.get_settings()
    monkeypatch.setattr(settings, "aqualens_fake_gemini", False)
    monkeypatch.setattr(type(settings), "gemini_api_keys", property(lambda self: ["key"]))
    calls: list[int] = []

    def model(**_):
        calls.append(1)
        return reasoning.ReasoningBundle(
            recommendation="Sample the inlet.", reasoning="Model text.", limitations="None."
        )

    monkeypatch.setattr(reasoning, "generate_reasoning", model)
    return calls


def test_a_re_score_after_verified_evidence_keeps_the_model_explanation(
    db_engine, sample_polygon, budget, monkeypatch
):
    """Only the operator or an organisation makes evidence verified: the budget never applies."""
    with Session(get_engine()) as db:
        sess = _seed_session(db, _seed_water_body(db, sample_polygon))
        session_id = sess.id
    run_full(session_id)  # no budget yet (fake narrator)
    budget(8)
    _spent(sample_polygon, 1)  # the public budget is now used
    calls = _real_model(monkeypatch)
    rescore_with_new_evidence(session_id)
    with Session(get_engine()) as db:
        risk = db.exec(select(RiskAssessment).where(RiskAssessment.session_id == session_id)).one()
    assert calls == [1] and risk.model_id != BUDGET_NARRATOR


def test_the_public_budget_state_is_cached_briefly(client, db_engine, sample_polygon, budget):
    budget(100)
    first = client.get("/api/v1/health/ai-budget").json()["calls_today"]
    _spent(sample_polygon, 5)
    assert client.get("/api/v1/health/ai-budget").json()["calls_today"] == first  # cached


def test_the_budget_day_is_googles_pacific_day(db_engine, sample_polygon, budget):
    """Google resets daily limits at midnight Pacific time: so does the budget."""
    budget(100)
    # 06:30 UTC on 21 Oct is 23:30 on 20 Oct in California (PDT): the previous quota day.
    _spent(sample_polygon, 7, when=datetime(2026, 10, 21, 6, 30, tzinfo=UTC))
    _spent(sample_polygon, 3, when=datetime(2026, 10, 21, 7, 30, tzinfo=UTC))  # 00:30 PDT
    with Session(get_engine()) as db:
        assert ai_budget.calls_today(db, now=datetime(2026, 10, 21, 12, 0, tzinfo=UTC)) == 3
    winter = ai_budget._next_day_start(datetime(2026, 12, 1, 12, 0, tzinfo=UTC))
    assert winter == datetime(2026, 12, 2, 8, 0, tzinfo=UTC)  # PST, UTC-8
    change = ai_budget._next_day_start(datetime(2026, 11, 1, 6, 0, tzinfo=UTC))  # 31 Oct, PDT
    assert change == datetime(2026, 11, 1, 7, 0, tzinfo=UTC)  # midnight before the clocks go back
