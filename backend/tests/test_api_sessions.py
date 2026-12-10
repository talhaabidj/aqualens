"""API tests for water bodies and monitoring sessions."""

from __future__ import annotations

import time
from uuid import UUID, uuid4

from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_water_body_and_session(client: TestClient, sample_polygon):
    payload = {
        "name": "API Lake",
        "geometry": sample_polygon,
        "description": "Pytest fixture",
    }
    wb_response = client.post("/api/v1/water-bodies", json=payload)
    assert wb_response.status_code == 201
    wb = wb_response.json()
    assert wb["name"] == "API Lake"
    assert wb["area_km2"] > 0

    session_response = client.post(
        "/api/v1/sessions",
        json={"water_body_id": wb["id"], "max_cloud_cover": 40},
    )
    assert session_response.status_code == 201
    session = session_response.json()
    assert session["water_body"]["id"] == wb["id"]

    # BackgroundTasks runs synchronously inside TestClient lifespan; the
    # status should reach `complete` after a tiny grace period.
    for _ in range(20):
        detail = client.get(f"/api/v1/sessions/{session['id']}").json()
        if detail["status"] == "complete":
            break
        time.sleep(0.1)
    else:
        raise AssertionError("session did not complete")

    assert len(detail["indices"]) == 6
    assert detail["risk"] is not None
    assert detail["risk"]["recommendation"]


def test_create_session_with_new_water_body_inline(client: TestClient, sample_polygon):
    response = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {
                "name": "Inline Lake",
                "geometry": sample_polygon,
                "source": "user_drawn",
            },
            "max_cloud_cover": 30,
        },
    )
    assert response.status_code == 201
    assert response.json()["water_body"]["name"] == "Inline Lake"


def test_list_sessions_returns_created_session(client: TestClient, sample_polygon):
    client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {
                "name": "List Lake",
                "geometry": sample_polygon,
            },
        },
    )
    response = client.get("/api/v1/sessions")
    assert response.status_code == 200
    body = response.json()
    assert any(item["water_body_name"] == "List Lake" for item in body)


def test_bulk_delete_water_bodies_removes_selected_rows(client: TestClient, sample_polygon):
    created_ids: list[str] = []
    for i in range(2):
        resp = client.post(
            "/api/v1/water-bodies",
            json={
                "name": f"Bulk Lake {i}",
                "geometry": sample_polygon,
            },
        )
        assert resp.status_code == 201
        created_ids.append(resp.json()["id"])

    bulk = client.post("/api/v1/water-bodies/bulk-delete", json={"ids": created_ids})
    assert bulk.status_code == 200
    assert bulk.json() == {"requested_count": 2, "deleted_count": 2}

    for wb_id in created_ids:
        missing = client.get(f"/api/v1/water-bodies/{wb_id}")
        assert missing.status_code == 404


def test_bulk_delete_is_all_or_nothing_when_any_id_is_missing(client: TestClient, sample_polygon):
    resp = client.post(
        "/api/v1/water-bodies",
        json={"name": "AllOrNothing Lake", "geometry": sample_polygon},
    )
    assert resp.status_code == 201
    wb_id = resp.json()["id"]
    missing_id = str(uuid4())

    bulk = client.post("/api/v1/water-bodies/bulk-delete", json={"ids": [wb_id, missing_id]})
    assert bulk.status_code == 404
    detail = bulk.json()["detail"]
    assert detail["missing_ids"] == [missing_id]

    # The existing row must remain because the operation is transactional.
    still_there = client.get(f"/api/v1/water-bodies/{wb_id}")
    assert still_there.status_code == 200


def test_drinking_water_source_flag_round_trips(client: TestClient, sample_polygon):
    created = client.post(
        "/api/v1/water-bodies", json={"name": "Reservoir", "geometry": sample_polygon}
    ).json()
    assert created["drinking_water_source"] is False
    wb_id = created["id"]
    flagged = client.patch(
        f"/api/v1/water-bodies/{wb_id}", json={"drinking_water_source": True}
    ).json()
    assert flagged["drinking_water_source"] is True
    renamed = client.patch(f"/api/v1/water-bodies/{wb_id}", json={"name": "Intake"}).json()
    assert renamed["drinking_water_source"] is True  # a partial update leaves the flag alone


def test_only_failed_runs_can_be_removed(client: TestClient, sample_polygon):
    from sqlmodel import Session

    from app.core.database import get_engine
    from app.models.session import MonitoringSession, SessionStatus

    created = client.post(
        "/api/v1/sessions",
        json={"new_water_body": {"name": "Delete Lake", "geometry": sample_polygon}},
    ).json()
    session_id = created["id"]
    for _ in range(20):
        if client.get(f"/api/v1/sessions/{session_id}").json()["status"] == "complete":
            break
        time.sleep(0.1)
    assert client.delete(f"/api/v1/sessions/{session_id}").status_code == 409  # a record stays

    with Session(get_engine()) as db:
        sess = db.get(MonitoringSession, UUID(session_id))
        sess.status = SessionStatus.FAILED
        db.add(sess)
        db.commit()
    assert client.delete(f"/api/v1/sessions/{session_id}").status_code == 204
    assert client.get(f"/api/v1/sessions/{session_id}").status_code == 404
    assert client.delete(f"/api/v1/sessions/{uuid4()}").status_code == 404


def _outline(west: float, south: float, east: float, north: float) -> dict[str, object]:
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {"type": "Polygon", "coordinates": [ring]}


def test_the_same_lake_traced_again_joins_its_water_body(client: TestClient):
    """QA doc 28, P0-1: a second visitor's tap on the same lake must not start a second lake."""
    first = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {
                "name": "Rawal Lake",
                "geometry": _outline(73.1, 33.69, 73.15, 33.72),
            }
        },
    ).json()
    # The same outline, and one a few metres different (a tap elsewhere on the lake).
    again = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {
                "name": "33.7, 73.12",
                "geometry": _outline(73.1, 33.69, 73.15, 33.72),
            }
        },
    ).json()
    nudged = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {
                "name": "Rawal",
                "geometry": _outline(73.1001, 33.69, 73.15, 33.7201),
            }
        },
    ).json()
    assert again["water_body"]["id"] == first["water_body"]["id"] == nudged["water_body"]["id"]
    assert again["water_body"]["name"] == "Rawal Lake"  # the first name stays


def test_a_different_outline_of_the_same_area_is_its_own_water_body(client: TestClient):
    lake = client.post(
        "/api/v1/sessions",
        json={"new_water_body": {"name": "Lake", "geometry": _outline(73.1, 33.69, 73.15, 33.72)}},
    ).json()
    wide_box = client.post(
        "/api/v1/sessions",
        json={"new_water_body": {"name": "Box", "geometry": _outline(73.05, 33.65, 73.2, 33.76)}},
    ).json()
    elsewhere = client.post(
        "/api/v1/sessions",
        json={"new_water_body": {"name": "Other", "geometry": _outline(74.1, 31.5, 74.15, 31.53)}},
    ).json()
    ids = {lake["water_body"]["id"], wide_box["water_body"]["id"], elsewhere["water_body"]["id"]}
    assert len(ids) == 3


def test_a_same_sized_outline_that_only_half_overlaps_is_its_own_water_body(client: TestClient):
    """Passes the area filter (same size) and fails the overlap test: IoU 1/3, under 0.9."""
    west = client.post(
        "/api/v1/sessions",
        json={"new_water_body": {"name": "West", "geometry": _outline(73.1, 33.69, 73.15, 33.72)}},
    ).json()
    shifted = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {"name": "East", "geometry": _outline(73.125, 33.69, 73.175, 33.72)}
        },
    ).json()
    assert west["water_body"]["id"] != shifted["water_body"]["id"]
    assert shifted["water_body"]["name"] == "East"


def _complete(client: TestClient, session_id: str) -> dict:
    """The session as the API shows it once the background run has finished."""
    for _ in range(50):
        body = client.get(f"/api/v1/sessions/{session_id}").json()
        if body["status"] == "complete":
            return body
        time.sleep(0.1)
    raise AssertionError(f"session did not complete: {body['status']}")


def test_the_newest_scene_already_assessed_is_returned_instead_of_run_again(
    client: TestClient, sample_polygon, monkeypatch
):
    from app.services.satellite.sample_provider import SampleProvider

    wb = client.post(
        "/api/v1/water-bodies", json={"name": "Dup Lake", "geometry": sample_polygon}
    ).json()
    first = client.post("/api/v1/sessions", json={"water_body_id": wb["id"]})
    assert first.status_code == 201
    done = _complete(client, first.json()["id"])
    scene = done["scene_id"]
    assert scene

    # The catalogue says the newest scene is the one already read.
    monkeypatch.setattr(SampleProvider, "newest_scene_id", lambda self, **kw: scene)
    again = client.post("/api/v1/sessions", json={"water_body_id": wb["id"]})
    assert again.status_code == 200
    assert again.headers["x-aqualens-reused"] == "scene"
    assert again.json()["id"] == done["id"]

    # force runs anyway, and a newer scene in the catalogue runs anyway.
    forced = client.post("/api/v1/sessions", json={"water_body_id": wb["id"], "force": True})
    assert forced.status_code == 201 and forced.json()["id"] != done["id"]
    monkeypatch.setattr(SampleProvider, "newest_scene_id", lambda self, **kw: "S2B_newer")
    newer = client.post("/api/v1/sessions", json={"water_body_id": wb["id"]})
    assert newer.status_code == 201 and newer.json()["id"] not in {done["id"], forced.json()["id"]}


def test_a_catalogue_that_cannot_be_asked_never_blocks_a_run(
    client: TestClient, sample_polygon, monkeypatch
):
    from app.services.satellite.sample_provider import SampleProvider

    def boom(self, **kw):
        raise OSError("catalogue down")

    monkeypatch.setattr(SampleProvider, "newest_scene_id", boom)
    wb = client.post(
        "/api/v1/water-bodies", json={"name": "Quiet Lake", "geometry": sample_polygon}
    ).json()
    assert client.post("/api/v1/sessions", json={"water_body_id": wb["id"]}).status_code == 201


def test_a_new_water_body_is_always_assessed(client: TestClient, sample_polygon, monkeypatch):
    from app.services.satellite.sample_provider import SampleProvider

    monkeypatch.setattr(SampleProvider, "newest_scene_id", lambda self, **kw: "anything")
    created = client.post(
        "/api/v1/sessions",
        json={"new_water_body": {"name": "Fresh Lake", "geometry": sample_polygon}},
    )
    assert created.status_code == 201


def test_a_completed_assessment_carries_its_bloom_extent(client: TestClient, sample_polygon):
    wb = client.post(
        "/api/v1/water-bodies", json={"name": "Bloom Lake", "geometry": sample_polygon}
    ).json()
    created = client.post("/api/v1/sessions", json={"water_body_id": wb["id"]}).json()
    done = _complete(client, created["id"])
    bloom = done["bloom"]
    assert bloom is not None and bloom["pixels"] > 0
    assert 0 <= bloom["share_above_24"] <= bloom["share_above_12"] <= 1
    # The sample provider has no georeference, so there is an extent but no map.
    assert bloom.get("png_url") is None
