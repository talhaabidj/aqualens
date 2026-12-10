"""Model configuration: retired ids are upgraded, agents get the right tier."""

from __future__ import annotations

import pytest

from app.core.config import RETIRED_MODELS, Settings
from app.services.agent import gemini_runtime
from app.services.agent.trace import TraceRecorder


def test_retired_model_ids_are_upgraded(monkeypatch):
    monkeypatch.setenv("GEMINI_EMBEDDING_MODEL", "text-embedding-004")
    monkeypatch.setenv("GEMINI_MODEL", "models/gemini-1.5-flash")
    s = Settings()
    assert s.gemini_embedding_model == "gemini-embedding-2"
    assert s.gemini_model == "gemini-2.5-flash"
    assert all(new not in RETIRED_MODELS for new in RETIRED_MODELS.values())


def test_current_model_ids_pass_through(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    assert Settings().gemini_model == "gemini-3.8-flash"


@pytest.mark.parametrize(
    ("agent", "tier"),
    [
        ("coordinator", "main"),
        ("analyst", "main"),
        ("scout", "lite"),
        ("historian", "lite"),
        ("reporter", "lite"),
        ("field_liaison", "lite"),
    ],
)
def test_model_for_routes_agents_and_records_the_choice(monkeypatch, agent, tier):
    monkeypatch.setenv("GEMINI_MODEL", "main-model")
    monkeypatch.setenv("GEMINI_MODEL_LITE", "lite-model")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        with TraceRecorder().record_agent(agent) as builder:
            chosen = gemini_runtime.model_for(builder)
        assert chosen == f"{tier}-model"
        assert builder.record.model == chosen
        assert builder.record.to_dict()["model"] == chosen
    finally:
        get_settings.cache_clear()
