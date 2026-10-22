"""Deterministic-first explanation reuse (M1): no model call when nothing has changed."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlmodel import Session, select

from app.core import config as config_module
from app.core.database import get_engine
from app.models.agent_trace import AgentTrace
from app.models.evidence import FieldEvidence, Odor, WaterColor
from app.models.footprint import AssessmentFootprint
from app.models.risk_assessment import RiskAssessment, RiskLevel, Urgency
from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody
from app.science import version as science_version
from app.services import explanation_cache, reasoning
from app.services.explanation_cache import explanation_key, find_reusable
from app.services.indices import IndexAggregate
from app.services.pipeline import run_full
from app.services.risk_model import RiskScore
from tests.test_pipeline import _seed_session, _seed_water_body

SCORE = RiskScore(0.36, RiskLevel.MEDIUM, Urgency.ELEVATED, {"ndci": 0.2, "fai": 0.1})
INDICES = [
    IndexAggregate("ndci", -0.011, -0.2, 0.3, 0.05, 1200, "low chlorophyll", ["B4", "B5"]),
    IndexAggregate("mndwi", 0.206, -0.1, 0.6, 0.1, 1200, "open water", ["B3", "B11"]),
]


def _session(**over) -> MonitoringSession:
    fields = {
        "water_body_id": UUID("a7bb9e32-c839-4822-9f81-3f329fd9f09f"),
        "start_date": date(2026, 9, 13),
        "end_date": date(2026, 10, 13),
        "scene_id": "S2B_MSIL2A_20261009",
        "water_fraction": 0.93,
    }
    return MonitoringSession(**{**fields, **over})


def _evidence(**over) -> FieldEvidence:
    fields = {"session_id": uuid4(), "water_color": WaterColor.GREEN, "odor": Odor.NONE}
    return FieldEvidence(**{**fields, "algae_present": True, "verified": True, **over})


def _key(sess=None, indices=INDICES, evidence=(), score=SCORE, mode="agentic") -> str:
    return explanation_key(sess or _session(), indices, evidence, score, mode=mode)


def test_key_is_stable_and_ignores_float_noise_and_row_identity():
    assert _key() == _key()
    noisy = [replace(INDICES[0], value=-0.011 + 1e-12), INDICES[1]]
    assert _key(indices=noisy) == _key(indices=list(reversed(INDICES)))
    # Same evidence content in a different session row gives the same key.
    assert _key(evidence=[_evidence()]) == _key(evidence=[_evidence()])


@pytest.mark.parametrize(
    "change",
    [
        {"sess": _session(scene_id="S2A_MSIL2A_20261012")},
        {"sess": _session(water_fraction=0.5)},
        {"sess": _session(water_body_id=uuid4())},
        {"indices": [replace(INDICES[0], value=0.15), INDICES[1]]},
        {"score": replace(SCORE, score=0.37)},
        {"score": replace(SCORE, contributors={"ndci": 0.3, "fai": 0.1})},
        {"evidence": [_evidence(dead_fish_count=3)]},
        {"mode": "single"},
    ],
)
def test_any_input_change_gives_a_new_key(change):
    assert _key(**change) != _key()


def test_science_version_is_part_of_the_key(monkeypatch):
    before = _key()
    monkeypatch.setattr(science_version, "SCIENCE_VERSION", "9.9.9")
    assert _key() != before


def test_a_prompt_change_gives_a_new_key(monkeypatch):
    """Text written under an older prompt is not reused once the prompt changes (QA doc 28)."""
    before = _key()
    monkeypatch.setattr(explanation_cache, "prompts_fingerprint", lambda: "changed")
    assert _key() != before


def test_editing_the_reporter_prompt_changes_the_fingerprint(tmp_path, monkeypatch):
    import shutil
    from importlib import resources

    copies = {}
    for package in ("app.services.agent.prompts", "app.services.prompts"):
        copies[package] = tmp_path / package
        shutil.copytree(str(resources.files(package)), copies[package])
    monkeypatch.setattr(explanation_cache.resources, "files", lambda package: copies[package])
    fingerprint = explanation_cache.prompts_fingerprint.__wrapped__
    before = fingerprint()
    reporter = copies["app.services.agent.prompts"] / "reporter.json"
    reporter.write_text(reporter.read_text().replace("cautious", "careful"))
    assert fingerprint() != before


def _assessment(
    db,
    wb,
    *,
    key,
    model_id="gemini-2.5-flash",
    status=SessionStatus.COMPLETE,
    agent_error=None,
    explanation_from=None,
) -> RiskAssessment:
    sess = _seed_session(db, wb)
    sess.status = status
    db.add(sess)
    trace_id = None
    if agent_error is not None:
        trace = AgentTrace(
            session_id=sess.id,
            coordinator_plan={},
            agent_runs=[{"agent": "historian", "error": agent_error}],
            gemini_model=model_id,
            total_tokens_in=0,
            total_tokens_out=0,
            total_latency_ms=0,
        )
        db.add(trace)
        db.flush()
        trace_id = trace.id
    risk = RiskAssessment(
        session_id=sess.id,
        score=0.36,
        level=RiskLevel.MEDIUM,
        urgency=Urgency.ELEVATED,
        recommendation="r",
        reasoning="because",
        limitations="l",
        model_id=model_id,
        agent_trace_id=trace_id,
        explanation_key=key,
        explanation_from=explanation_from,
    )
    db.add(risk)
    db.commit()
    db.refresh(risk)
    return risk


def test_only_clean_completed_model_explanations_are_reused(db_engine, sample_polygon):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        good = _assessment(db, wb, key="k")
        _assessment(db, wb, key="k", model_id="aqualens-fake-narrator")
        _assessment(db, wb, key="k", status=SessionStatus.FAILED)
        _assessment(db, wb, key="k", agent_error="quota exhausted")
        _assessment(db, wb, key="k", explanation_from=good.session_id)  # a copy, not an original
        _assessment(db, wb, key="other")
        current = _seed_session(db, wb)

        assert find_reusable(db, current, "k").id == good.id
        assert find_reusable(db, current, "missing") is None
        # An assessment never reuses its own earlier explanation.
        own = db.get(MonitoringSession, good.session_id)
        assert find_reusable(db, own, "k") is None


@pytest.fixture()
def live_model(db_engine, monkeypatch) -> Iterator[list[str]]:
    """Pretend a Gemini key is configured; every model call is recorded instead of sent."""
    monkeypatch.setenv("AQUALENS_FAKE_GEMINI", "0")
    config_module.get_settings.cache_clear()
    calls: list[str] = []

    def fake_call(*, user_json, **_):
        calls.append(user_json)
        return json.dumps({"recommendation": "Rec.", "reasoning": "Why.", "limitations": "Lim."})

    monkeypatch.setattr(reasoning, "_call_gemini", fake_call)
    yield calls
    config_module.get_settings.cache_clear()


def _run(wb_id) -> MonitoringSession:
    with Session(get_engine()) as db:
        sess = _seed_session(db, db.get(WaterBody, wb_id))
        session_id = sess.id
    run_full(session_id)
    with Session(get_engine()) as db:
        return db.get(MonitoringSession, session_id)


def _risk(db, session_id) -> RiskAssessment:
    return db.exec(select(RiskAssessment).where(RiskAssessment.session_id == session_id)).one()


def test_identical_assessment_reuses_explanation_without_a_model_call(live_model, sample_polygon):
    with Session(get_engine()) as db:
        wb_id = _seed_water_body(db, sample_polygon).id

    first = _run(wb_id)
    second = _run(wb_id)
    assert first.status == second.status == SessionStatus.COMPLETE
    assert len(live_model) == 1  # the second assessment made no model call

    with Session(get_engine()) as db:
        a, b = _risk(db, first.id), _risk(db, second.id)
        assert a.explanation_from is None and a.explanation_key
        assert b.explanation_from == first.id and b.explanation_key == a.explanation_key
        assert (b.reasoning, b.model_id, b.score) == (a.reasoning, a.model_id, a.score)
        receipt = db.exec(
            select(AssessmentFootprint).where(AssessmentFootprint.session_id == second.id)
        ).one()
        assert receipt.receipt["llm_calls"] == 0 and receipt.receipt["llm_tokens"] == 0


def test_new_evidence_gets_a_fresh_explanation(live_model, sample_polygon):
    with Session(get_engine()) as db:
        wb_id = _seed_water_body(db, sample_polygon).id
    _run(wb_id)

    with Session(get_engine()) as db:
        sess = _seed_session(db, db.get(WaterBody, wb_id))
        db.add(_evidence(session_id=sess.id, dead_fish_count=4))
        db.commit()
        session_id = sess.id
    run_full(session_id)

    assert len(live_model) == 2
    with Session(get_engine()) as db:
        assert _risk(db, session_id).explanation_from is None


def test_offline_narrator_never_looks_up_reuse(db_engine, sample_polygon, monkeypatch):
    looked_up: list[str] = []
    monkeypatch.setattr(explanation_cache, "find_reusable", lambda *a, **k: looked_up.append("x"))
    with Session(get_engine()) as db:
        wb_id = _seed_water_body(db, sample_polygon).id
    _run(wb_id)
    _run(wb_id)
    assert looked_up == []
