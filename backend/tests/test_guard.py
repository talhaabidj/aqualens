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
        guard.LIVE_READS.clear()
        guard.CREATIONS.clear()

    yield apply
    config_module.get_settings.cache_clear()
    guard.ASSESSMENTS.clear()
    guard.LIVE_READS.clear()
    guard.CREATIONS.clear()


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


def test_an_edge_header_names_the_client_behind_a_changing_proxy_chain():
    """Behind Cloudflare and Render's proxy, X-Forwarded-For's right-hand entry is a proxy that
    changes per request; Cloudflare's CF-Connecting-IP is the client, and is used when configured.
    """

    class Req:
        def __init__(self, headers: dict[str, str]):
            self.headers = headers
            self.client = type("C", (), {"host": "10.0.0.1"})()

    first = Req({"x-forwarded-for": "198.51.100.7, 172.70.1.1", "cf-connecting-ip": "198.51.100.7"})
    second = Req(
        {"x-forwarded-for": "198.51.100.7, 172.70.2.2", "cf-connecting-ip": "198.51.100.7"}
    )
    assert guard.client_address(first, 1) != guard.client_address(second, 1)  # the bug
    assert guard.client_address(first, 1, "cf-connecting-ip") == "198.51.100.7"
    assert guard.client_address(second, 1, "cf-connecting-ip") == "198.51.100.7"
    # Without the header (a request that did not come through the edge) the old rule applies.
    assert guard.client_address(Req({"x-forwarded-for": "203.0.113.9"}), 1, "cf-connecting-ip") == (
        "203.0.113.9"
    )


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


def test_organisation_keys_are_issued_by_the_operator_and_stored_as_a_hash(client, configured):
    configured(AQUALENS_ADMIN_TOKEN="op")
    body = {"organisation": "Islamabad Water", "assessments_per_hour": 3}
    assert client.post("/api/v1/api-keys", json=body).status_code == 403
    issued = client.post("/api/v1/api-keys", json=body, headers={"Authorization": "Bearer op"})
    assert issued.status_code == 201
    key = issued.json()["key"]
    assert key.startswith("aql_") and issued.json()["key_prefix"] == key[:12]
    listed = client.get("/api/v1/api-keys", headers={"Authorization": "Bearer op"}).json()
    assert listed[0]["organisation"] == "Islamabad Water" and "key" not in listed[0]

    from sqlmodel import Session

    from app.core.database import get_engine
    from app.models.api_key import ApiKey

    with Session(get_engine()) as db:
        from uuid import UUID

        stored = db.get(ApiKey, UUID(listed[0]["id"]))
        assert stored.key_hash != key and key not in stored.key_hash


def test_an_organisation_key_replaces_the_anonymous_limits_with_its_own_quota(
    client, sample_polygon, configured
):
    configured(
        AQUALENS_ASSESSMENTS_PER_IP_PER_HOUR="1",
        AQUALENS_ASSESSMENTS_PER_HOUR="1",
        AQUALENS_ADMIN_TOKEN="op",
    )
    operator = {"Authorization": "Bearer op"}
    key = client.post(
        "/api/v1/api-keys",
        json={"organisation": "Lab", "assessments_per_hour": 3},
        headers=operator,
    ).json()
    body = {"new_water_body": {"name": "Lake", "geometry": sample_polygon}}
    with_key = {"X-API-Key": key["key"]}
    codes = [
        client.post("/api/v1/sessions", json=body, headers=with_key).status_code for _ in range(4)
    ]
    assert codes == [201, 201, 201, 429]  # its own quota of 3, past the anonymous limit of 1
    assert (
        client.post("/api/v1/sessions", json=body).status_code == 201
    )  # anonymous still has its 1
    assert (
        client.post("/api/v1/sessions", json=body, headers={"X-API-Key": "aql_forged"}).status_code
        == 401
    )

    client.delete(f"/api/v1/api-keys/{key['id']}", headers=operator)
    revoked = client.post("/api/v1/sessions", json=body, headers=with_key)
    assert revoked.status_code == 401


def test_api_keys_are_off_when_no_operator_key_is_configured(client, configured):
    """A key lifts the anonymous limits, so issuing one must never be open."""
    configured(AQUALENS_ADMIN_TOKEN="")
    body = {"organisation": "Anyone", "assessments_per_hour": 10000}
    assert client.post("/api/v1/api-keys", json=body).status_code == 503
    assert client.get("/api/v1/api-keys").status_code == 503
    assert client.delete("/api/v1/api-keys/00000000-0000-0000-0000-000000000000").status_code == 503


def test_new_twelve_month_views_are_limited_but_cached_ones_are_free(
    client, sample_polygon, configured, monkeypatch
):
    from app.services import trend

    configured(
        AQUALENS_USE_SAMPLE_PROVIDER="0",
        AQUALENS_LIVE_READS_PER_IP_PER_HOUR="1",
        AQUALENS_LIVE_READS_PER_HOUR="5",
    )
    monkeypatch.setattr(trend, "month_look", lambda geometry, first, last: None)
    trend._CACHE.clear()
    trend._CURRENT.clear()
    first, second = _water_body(client, sample_polygon), _water_body(client, sample_polygon)
    assert client.get(f"/api/v1/water-bodies/{first}/trend?months=2").status_code == 200
    # a repeat view of `first` is fully cached, so it is free
    assert client.get(f"/api/v1/water-bodies/{first}/trend?months=2").status_code == 200
    # a new water body reads live imagery: past this client's limit of one
    assert client.get(f"/api/v1/water-bodies/{second}/trend?months=2").status_code == 429


def test_new_water_bodies_are_limited_per_client_but_not_for_an_organisation(
    client, sample_polygon, configured
):
    configured(AQUALENS_WATER_BODIES_PER_IP_PER_HOUR="2", AQUALENS_ADMIN_TOKEN="op")
    body = {"name": "Lake", "geometry": sample_polygon}
    codes = [client.post("/api/v1/water-bodies", json=body).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
    issued = client.post(
        "/api/v1/api-keys",
        json={"organisation": "Lake Utility"},
        headers={"Authorization": "Bearer op"},
    ).json()
    with_key = client.post("/api/v1/water-bodies", json=body, headers={"X-API-Key": issued["key"]})
    assert with_key.status_code == 201
    unknown = client.post("/api/v1/water-bodies", json=body, headers={"X-API-Key": "nope"})
    assert unknown.status_code == 401


def test_a_public_deployment_without_an_operator_key_refuses_to_start():
    with pytest.raises(RuntimeError, match="AQUALENS_ADMIN_TOKEN"):
        guard.check_public_deployment(None, {"K_SERVICE": "aqualens-api"})
    guard.check_public_deployment("op", {"K_SERVICE": "aqualens-api"})  # configured: starts
    guard.check_public_deployment(None, {})  # local development: open, as documented
