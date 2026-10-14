"""Model response cache (M5): an identical request reuses the stored response, nothing else does."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from app.core import config as config_module
from app.models import MonitoringSession, SessionStatus
from app.models.llm_cache import LlmResponseCache
from app.services.agent import response_cache
from app.services.agent.orchestrator import run_orchestrator
from tests.test_agent_orchestrator import _AOI, _INDICES, _RISK, _seed, stub_agents  # noqa: F401

KEY_PARTS = {"model": "gemini-2.5-flash", "system": "sys", "user": '{"a":1}', "schema": "Plan"}


def test_key_changes_with_every_part_and_parts_cannot_merge():
    base = response_cache.request_key(**KEY_PARTS)
    assert base == response_cache.request_key(**KEY_PARTS)
    for part in KEY_PARTS:
        assert response_cache.request_key(**{**KEY_PARTS, part: KEY_PARTS[part] + "x"}) != base
    shifted = {**KEY_PARTS, "system": "sy", "user": 's{"a":1}'}
    assert response_cache.request_key(**shifted) != base


def _store(db, key="k", **over):
    args = {"agent": "coordinator", "model": "gemini-2.5-flash", "response": {"plan": [1]}}
    response_cache.store(db, key, tokens_in=800, tokens_out=300, **{**args, **over})


def test_store_then_hit_counts_hits_and_reports_cost(db_session: Session):
    assert response_cache.lookup(db_session, "k") is None
    _store(db_session)
    first, second = response_cache.lookup(db_session, "k"), response_cache.lookup(db_session, "k")
    assert first.response == {"plan": [1]} and first.model == "gemini-2.5-flash"
    assert (first.hits, second.hits) == (1, 2)
    assert first.tokens_in + first.tokens_out == 1100


def test_expired_entries_miss_and_a_store_refreshes_them(db_session: Session):
    _store(db_session)
    row = db_session.exec(select(LlmResponseCache)).one()
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.add(row)
    db_session.commit()
    assert response_cache.lookup(db_session, "k") is None
    _store(db_session, response={"plan": [2]})
    assert response_cache.lookup(db_session, "k").response == {"plan": [2]}
    assert len(db_session.exec(select(LlmResponseCache)).all()) == 1


def test_ttl_zero_disables_the_cache(db_session: Session, monkeypatch):
    monkeypatch.setenv("AQUALENS_LLM_CACHE_TTL_HOURS", "0")
    config_module.get_settings.cache_clear()
    try:
        _store(db_session)
        assert response_cache.lookup(db_session, "k") is None
        assert db_session.exec(select(LlmResponseCache)).all() == []
    finally:
        monkeypatch.delenv("AQUALENS_LLM_CACHE_TTL_HOURS")
        config_module.get_settings.cache_clear()


def _orchestrate(db: Session, wb, prior_session_count: int):
    sess = MonitoringSession(
        water_body_id=wb.id,
        start_date=datetime(2026, 5, 1).date(),
        end_date=datetime(2026, 5, 16).date(),
        max_cloud_cover=30.0,
        status=SessionStatus.PROCESSING,
        scene_id="S2A_TEST",
    )
    db.add(sess)
    db.commit()
    return run_orchestrator(
        db=db,
        water_body=wb,
        session_id=sess.id,
        aoi_geojson=wb.geometry,
        start_date="2026-05-01",
        end_date="2026-05-16",
        max_cloud_cover=30.0,
        indices=_INDICES,
        risk=_RISK,
        aoi=_AOI,
        evidence=[],
        prior_session_count=prior_session_count,
        scene_id="S2A_TEST",
    )


def _coordinator(result) -> dict:
    return next(r for r in result.trace_payload["agent_runs"] if r["agent"] == "coordinator")


def test_coordinator_plans_once_per_situation(db_session: Session, stub_agents):  # noqa: F811
    wb, _ = _seed(db_session)
    first = _orchestrate(db_session, wb, prior_session_count=3)
    # More history, same situation: the request is identical, so the plan is reused.
    second = _orchestrate(db_session, wb, prior_session_count=4)
    assert stub_agents["coordinator"] == 1
    assert _coordinator(second)["llm_calls"] == 0
    cache = _coordinator(second)["outputs"]["cache"]
    assert cache["reused"] is True and cache["hits"] == 1
    assert second.trace_payload["coordinator_plan"] == first.trace_payload["coordinator_plan"]
    # The Historian still runs: reuse changes who wrote the plan, not what it says.
    assert stub_agents["historian"] == 2

    # A different situation (no history) is a different request.
    _orchestrate(db_session, wb, prior_session_count=0)
    assert stub_agents["coordinator"] == 2


def test_disabled_cache_calls_the_coordinator_every_time(
    db_session: Session, stub_agents, monkeypatch  # noqa: F811
):
    monkeypatch.setenv("AQUALENS_LLM_CACHE_TTL_HOURS", "0")
    config_module.get_settings.cache_clear()
    try:
        wb, _ = _seed(db_session)
        _orchestrate(db_session, wb, prior_session_count=3)
        _orchestrate(db_session, wb, prior_session_count=3)
        assert stub_agents["coordinator"] == 2
    finally:
        monkeypatch.delenv("AQUALENS_LLM_CACHE_TTL_HOURS")
        config_module.get_settings.cache_clear()
