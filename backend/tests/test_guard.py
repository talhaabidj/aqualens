"""Public-deployment protection: the operator key and the assessment rate limits."""

from __future__ import annotations

import pytest

from app.core import config as config_module
from app.core import guard


@pytest.fixture()
def configured(monkeypatch):
    """Set guard settings for one test, then restore the cached settings."""

    def apply(**env: str) -> None:
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        config_module.get_settings.cache_clear()
        guard.ASSESSMENTS.clear()

    yield apply
    config_module.get_settings.cache_clear()
    guard.ASSESSMENTS.clear()


def _water_body(client, sample_polygon) -> str:
    return client.post(
        "/api/v1/water-bodies", json={"name": "Lake", "geometry": sample_polygon}
    ).json()["id"]


def test_without_an_operator_key_editing_stays_open(client, sample_polygon, configured):
    configured()
    wb = _water_body(client, sample_polygon)
    assert client.patch(f"/api/v1/water-bodies/{wb}", json={"name": "Renamed"}).status_code == 200


def test_operator_key_guards_delete_edit_and_bulk_delete(client, sample_polygon, configured):
    configured(AQUALENS_ADMIN_TOKEN="s3cret-operator-key")
    wb = _water_body(client, sample_polygon)  # creating stays open: the wizard needs it
    edit = {"drinking_water_source": True}
    assert client.patch(f"/api/v1/water-bodies/{wb}", json=edit).status_code == 403
    assert client.delete(f"/api/v1/water-bodies/{wb}").status_code == 403
    assert client.post("/api/v1/water-bodies/bulk-delete", json={"ids": [wb]}).status_code == 403
    wrong = {"Authorization": "Bearer nope"}
    assert client.delete(f"/api/v1/water-bodies/{wb}", headers=wrong).status_code == 403

    ok = {"Authorization": "Bearer s3cret-operator-key"}
    assert client.patch(f"/api/v1/water-bodies/{wb}", json=edit, headers=ok).json()[
        "drinking_water_source"
    ]
    assert client.delete(f"/api/v1/water-bodies/{wb}", headers=ok).status_code == 204


def test_assessments_are_limited_per_client_and_overall(client, sample_polygon, configured):
    configured(AQUALENS_ASSESSMENTS_PER_IP_PER_HOUR="2", AQUALENS_ASSESSMENTS_PER_HOUR="100")
    body = {"new_water_body": {"name": "Lake", "geometry": sample_polygon}}
    assert [client.post("/api/v1/sessions", json=body).status_code for _ in range(3)] == [
        201,
        201,
        429,
    ]
    limited = client.post("/api/v1/sessions", json=body)
    assert (
        "Try again in about" in limited.json()["detail"] and int(limited.headers["Retry-After"]) > 0
    )


def test_sliding_window_expires_old_events():
    window = guard.SlidingWindow(window=10)
    assert window.hit("a", 2, now=0) == 0 and window.hit("a", 2, now=1) == 0
    assert window.hit("a", 2, now=5) == pytest.approx(5)  # oldest event leaves at t=10
    assert window.hit("a", 2, now=10) == 0  # it has
    assert window.hit("b", 0, now=0) == 0  # 0 means no limit


def test_client_address_trusts_only_the_configured_proxies():
    class Req:
        def __init__(self, xff: str):
            self.headers = {"x-forwarded-for": xff}
            self.client = type("C", (), {"host": "10.0.0.1"})()

    forged = Req(
        "6.6.6.6, 203.0.113.9"
    )  # the client prepended 6.6.6.6; Cloud Run appended the real one
    assert guard.client_address(forged, 1) == "203.0.113.9"
    assert guard.client_address(forged, 0) == "10.0.0.1"


def test_browsers_may_send_patch_and_the_operator_key_cross_origin(client):
    """The web app runs on another origin: PATCH (rename, drinking-water flag) and the
    Authorization header must pass the CORS preflight."""
    origin = "http://localhost:3000"
    preflight = client.options(
        "/api/v1/water-bodies/00000000-0000-0000-0000-000000000000",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
    assert "PATCH" in preflight.headers["access-control-allow-methods"]
    assert "authorization" in preflight.headers["access-control-allow-headers"].lower()
