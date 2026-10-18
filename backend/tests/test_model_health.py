"""Model health: a retired Gemini model is noticed, other errors are not alarms."""

from __future__ import annotations

from types import SimpleNamespace

from app.core.config import get_settings
from app.services import model_health


class ApiError(Exception):
    def __init__(self, code: int):
        super().__init__(f"HTTP {code}")
        self.code = code


def client(fail: dict[str, int]):
    def get(model: str):
        if model in fail:
            raise ApiError(fail[model])
        return {"name": model}

    return SimpleNamespace(models=SimpleNamespace(get=get))


def settings(**over):
    base = get_settings().model_copy(
        update={
            "aqualens_fake_gemini": False,
            "google_api_key": "k",
            "gemini_model": "gemini-2.5-flash",
            "gemini_model_lite": "gemini-3.5-flash-lite",
            "gemini_embedding_model": "gemini-embedding-2",
        }
    )
    return base.model_copy(update=over)


def test_all_models_served_is_ok():
    result = model_health.check(settings(), client({}))
    assert result["status"] == "ok"
    assert [r["name"] for r in result["models"]] == [
        "gemini-2.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-embedding-2",
    ]


def test_a_404_means_retired_and_other_errors_mean_unknown():
    retired = model_health.check(settings(), client({"gemini-embedding-2": 404}))
    assert retired["status"] == "retired"
    assert {"name": "gemini-embedding-2", "available": False, "code": 404} in retired["models"]
    overloaded = model_health.check(settings(), client({"gemini-2.5-flash": 503}))
    assert overloaded["status"] == "unknown"


def test_the_fake_model_or_no_key_is_not_checked():
    assert model_health.check(settings(aqualens_fake_gemini=True))["status"] == "not_checked"
    assert model_health.check(settings(google_api_key=""))["reason"] == "no API key"


def test_the_endpoint_reports_not_checked_in_tests(client):
    from app.api.v1.endpoints import health

    health._CACHE.clear()
    assert client.get("/api/v1/health/models").json()["status"] == "not_checked"
    health._CACHE.clear()


def test_an_unknown_answer_is_asked_again_sooner_than_a_definite_one(client, monkeypatch):
    from app.api.v1.endpoints import health

    health._CACHE.clear()
    answers = iter([{"status": "unknown", "models": []}, {"status": "ok", "models": []}])
    monkeypatch.setattr(model_health, "check", lambda: next(answers))
    # Readings: store (0); check (400, expired: 0 + 300) and store (400); check (500, cached).
    clock = iter([0.0, 400.0, 400.0, 500.0])
    monkeypatch.setattr(health, "_now", lambda: next(clock))
    assert client.get("/api/v1/health/models").json()["status"] == "unknown"
    assert client.get("/api/v1/health/models").json()["status"] == "ok"  # 400 s > 300 s retry
    assert client.get("/api/v1/health/models").json()["status"] == "ok"  # cached for the hour
    health._CACHE.clear()
