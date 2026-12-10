"""Tests for the Gemini-backed narrative generator."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.models.risk_assessment import RiskLevel, Urgency
from app.models.spectral_index import IndexName
from app.models.water_body import WaterBody
from app.services import reasoning
from app.services.indices import IndexAggregate
from app.services.risk_model import RiskScore


def _water_body() -> WaterBody:
    return WaterBody(
        id=uuid4(),
        name="Lake Test",
        description=None,
        geometry={
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
        },
        centroid={"type": "Point", "coordinates": [0.5, 0.5]},
        area_km2=12.5,
        source="test",
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )


def _aggregates() -> list[IndexAggregate]:
    return [
        IndexAggregate(
            name=name,
            value=0.2,
            min_value=-0.1,
            max_value=0.4,
            stddev=0.05,
            sample_count=100,
            interpretation="elevated",
            bands=["B03", "B11"],
        )
        for name in IndexName
    ]


def _score() -> RiskScore:
    return RiskScore(
        score=0.62,
        level=RiskLevel.MEDIUM,
        urgency=Urgency.ELEVATED,
        contributors={"ndci": 0.18, "ndti": 0.12},
    )


def test_fake_gemini_mode_returns_deterministic_bundle(monkeypatch):
    monkeypatch.setattr(
        reasoning.get_settings(),
        "aqualens_fake_gemini",
        True,
    )
    bundle = reasoning.generate_reasoning(
        score=_score(),
        indices=_aggregates(),
        evidence=[],
        water_body=_water_body(),
    )
    assert bundle.recommendation
    assert bundle.reasoning
    assert bundle.limitations


def test_real_path_parses_json_response(monkeypatch):
    settings = reasoning.get_settings()
    monkeypatch.setattr(settings, "aqualens_fake_gemini", False)
    monkeypatch.setattr(settings, "google_api_key", "fake-key")

    payload = """
    {
      "recommendation": "Send a sampling team within seven days.",
      "reasoning": "NDCI and NDTI are elevated, consistent with an early bloom.",
      "limitations": "Advisory only; no laboratory confirmation has been performed."
    }
    """

    with patch.object(reasoning, "_call_gemini", return_value=payload) as call:
        bundle = reasoning.generate_reasoning(
            score=_score(),
            indices=_aggregates(),
            evidence=[],
            water_body=_water_body(),
        )

    assert call.call_count == 1
    assert "sampling" in bundle.recommendation.lower()


def test_real_path_retries_once_on_invalid_json(monkeypatch):
    settings = reasoning.get_settings()
    monkeypatch.setattr(settings, "aqualens_fake_gemini", False)
    monkeypatch.setattr(settings, "google_api_key", "fake-key")

    good_payload = (
        '{"recommendation": "Investigate", "reasoning": "Both NDCI and NDTI elevated.",'
        ' "limitations": "Advisory only — confirm with field sampling."}'
    )
    side_effect = ["not json at all", good_payload]
    with patch.object(reasoning, "_call_gemini", side_effect=side_effect) as call:
        bundle = reasoning.generate_reasoning(
            score=_score(),
            indices=_aggregates(),
            evidence=[],
            water_body=_water_body(),
        )

    assert call.call_count == 2
    assert bundle.recommendation == "Investigate"


def test_missing_api_key_raises_configuration_error(monkeypatch):
    settings = reasoning.get_settings()
    monkeypatch.setattr(settings, "aqualens_fake_gemini", False)
    monkeypatch.setattr(settings, "google_api_key", None)
    with pytest.raises(reasoning.ConfigurationError):
        reasoning.generate_reasoning(
            score=_score(),
            indices=_aggregates(),
            evidence=[],
            water_body=_water_body(),
        )


def test_fallback_keys_come_after_the_main_key_and_old_names_are_ignored(monkeypatch):
    """The main key first; GOOGLE_API_KEY_FALLBACKS only after it; leftover old names unread."""
    from app.core import config as config_module

    monkeypatch.setenv("GOOGLE_API_KEY", "primary-key")
    monkeypatch.setenv("GOOGLE_API_KEY_FALLBACK", "old-name-key")
    monkeypatch.setenv("GOOGLE_API_KEY_FALLBACKS", " second-key, primary-key ,third-key,")
    config_module.get_settings.cache_clear()
    try:
        assert config_module.get_settings().gemini_api_keys == [
            "primary-key",
            "second-key",
            "third-key",
        ]
    finally:
        config_module.get_settings.cache_clear()


def test_without_fallbacks_there_is_one_key(monkeypatch):
    from app.core import config as config_module

    monkeypatch.setenv("GOOGLE_API_KEY", "primary-key")
    monkeypatch.delenv("GOOGLE_API_KEY_FALLBACKS", raising=False)
    config_module.get_settings.cache_clear()
    try:
        assert config_module.get_settings().gemini_api_keys == ["primary-key"]
    finally:
        config_module.get_settings.cache_clear()


def test_quota_on_the_only_key_raises_for_the_pipeline_to_handle(monkeypatch):
    settings = reasoning.get_settings()
    monkeypatch.setattr(settings, "aqualens_fake_gemini", False)
    monkeypatch.setattr(settings, "google_api_key", "primary-key")

    def fake_call(*, user_json, system_instruction, model, api_key):
        raise reasoning.QuotaExceededError("429 RESOURCE_EXHAUSTED: quota exceeded for model")

    with (
        patch.object(reasoning, "_call_gemini", side_effect=fake_call) as call,
        pytest.raises(RuntimeError),
    ):
        reasoning.generate_reasoning(
            score=_score(), indices=_aggregates(), evidence=[], water_body=_water_body()
        )
    assert call.call_count == 1 and call.call_args.kwargs["api_key"] == "primary-key"


def test_quota_classifier_recognises_common_signals():
    cases = [
        Exception("429 RESOURCE_EXHAUSTED: quota for 'gemini-2.5-flash'"),
        Exception("Quota exceeded for project"),
        Exception("rate limit reached"),
    ]
    for exc in cases:
        assert reasoning._looks_like_quota_error(exc), exc

    not_quota = [
        Exception("Invalid API key"),
        Exception("ValidationError on response_schema"),
    ]
    for exc in not_quota:
        assert not reasoning._looks_like_quota_error(exc), exc
