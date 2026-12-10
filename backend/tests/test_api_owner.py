"""A second browser cannot read sessions, places, or photos."""

from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

OTHER_KEY = "other-owner-key-0123456789"


def _jpeg() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (8, 8), (10, 90, 120)).save(buf, format="JPEG")
    return buf.getvalue()


def test_missing_owner_key_is_rejected(client: TestClient):
    bare = TestClient(client.app)
    assert bare.get("/api/v1/sessions").status_code == 401
    assert bare.get("/api/v1/water-bodies").status_code == 401


def test_other_owner_cannot_read_session_or_place(client: TestClient, sample_polygon):
    created = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {"name": "Private Lake", "geometry": sample_polygon},
        },
    )
    assert created.status_code == 201
    session_id = created.json()["id"]
    water_body_id = created.json()["water_body"]["id"]

    other = {"X-Owner-Key": OTHER_KEY}
    assert client.get(f"/api/v1/sessions/{session_id}", headers=other).status_code == 404
    assert client.get("/api/v1/sessions", headers=other).json() == []
    assert client.get(f"/api/v1/water-bodies/{water_body_id}", headers=other).status_code == 404
    assert client.get(f"/api/v1/sessions/{session_id}/evidence", headers=other).status_code == 404
    assert client.get(f"/api/v1/sessions/{session_id}/report", headers=other).status_code == 404
    assert client.get(f"/api/v1/sessions/{session_id}/indices", headers=other).status_code == 404
    assert client.get(f"/api/v1/sessions/{session_id}/risk", headers=other).status_code == 404
    assert client.get(f"/api/v1/sessions/{session_id}/drivers", headers=other).status_code == 404
    trace = client.get(f"/api/v1/sessions/{session_id}/trace", headers=other)
    assert trace.status_code == 404
    assert trace.json()["detail"] == "Session not found"
    assert client.get("/api/v1/water-bodies", headers=other).json() == []


def test_other_owner_cannot_download_photo(client: TestClient, sample_polygon):
    created = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {"name": "Photo Lake", "geometry": sample_polygon},
        },
    )
    session_id = created.json()["id"]
    submit = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        data={"water_color": "green", "odor": "none", "notes": "shore"},
        files={"photo": ("shore.jpg", _jpeg(), "image/jpeg")},
    )
    assert submit.status_code == 201
    photo_url = submit.json()["photo_url"]

    owned = client.get(photo_url)
    assert owned.status_code == 200
    assert owned.headers["content-type"].startswith("image/jpeg")

    assert client.get(photo_url, headers={"X-Owner-Key": OTHER_KEY}).status_code == 404
    bare = TestClient(client.app)
    assert bare.get(photo_url).status_code == 401
    assert client.get(f"/uploads/{session_id}/../../etc/passwd").status_code == 404
