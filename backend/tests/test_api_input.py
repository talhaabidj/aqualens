"""Hostile and boundary input: every client mistake answers 4xx with a readable message, never 500."""

from __future__ import annotations

import io
import json
from uuid import uuid4

import numpy as np
import pytest
from affine import Affine
from PIL import Image

from app.services import surface_water


def _square(lon: float = 73.3, lat: float = 33.7, d: float = 0.01) -> dict:
    ring = [[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]
    return {"type": "Polygon", "coordinates": [ring]}


def _session(client) -> str:
    body = {"new_water_body": {"name": "Input Lake", "geometry": _square()}}
    return client.post("/api/v1/sessions", json=body).json()["id"]


@pytest.mark.parametrize("query", ["limit=-1", "offset=-1", "limit=0", "limit=100000"])
def test_water_body_list_bounds_are_validated(client, query):
    response = client.get(f"/api/v1/water-bodies?{query}")
    assert response.status_code == 422


def test_validation_errors_never_echo_the_input(client):
    huge = "y" * 200_000
    response = client.post(
        "/api/v1/water-bodies",
        json={"name": "x", "description": huge, "geometry": _square()},
    )
    assert response.status_code == 422
    assert huge[:1000] not in response.text
    detail = response.json()["detail"][0]
    assert set(detail) == {"type", "loc", "msg"}
    assert detail["loc"] == ["body", "description"]


def test_nan_in_a_geometry_is_a_422_not_a_500(client):
    body = '{"name": "x", "geometry": {"type": "Polygon", "coordinates": [[[NaN, 33], [73.1, 33], [73.1, 33.1], [NaN, 33]]]}}'
    response = client.post(
        "/api/v1/water-bodies", content=body, headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert "out of range" in response.json()["detail"][0]["msg"]


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("a\x00b", 422),
        ("   ", 422),
        ("two\nlines", 422),
        ("  Trimmed Lake  ", 201),
        ("بحيرة 🌊 湖", 201),
    ],
)
def test_names_are_trimmed_and_free_of_control_characters(client, name, status):
    response = client.post("/api/v1/water-bodies", json={"name": name, "geometry": _square()})
    assert response.status_code == status
    if status == 201:
        assert response.json()["name"] == name.strip()


def test_a_description_may_have_line_breaks_but_no_nul(client):
    ok = client.post(
        "/api/v1/water-bodies",
        json={
            "name": "Prose Lake",
            "description": "North shore.\nSouth inlet.",
            "geometry": _square(),
        },
    )
    assert ok.status_code == 201
    bad = client.post(
        "/api/v1/water-bodies",
        json={"name": "Prose Lake", "description": "a\x00b", "geometry": _square()},
    )
    assert bad.status_code == 422


@pytest.mark.parametrize(
    "fields",
    [
        {"dead_fish_count": str(10**12)},
        {"complaints_count": "1000001"},
        {"rainfall_mm": "1e308"},
        {"rainfall_mm": "inf"},
        {"latitude": "33.7"},
        {"notes": "a\x00b"},
        {"reporter_name": "two\nlines"},
    ],
)
def test_impossible_field_evidence_is_refused(client, fields):
    session_id = _session(client)
    response = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        data={"water_color": "green", "odor": "none", **fields},
    )
    assert response.status_code == 422
    assert "input" not in json.dumps(response.json())


def _png(width: int, height: int) -> bytes:
    buf = io.BytesIO()
    Image.new("1", (width, height)).save(buf, "PNG")
    return buf.getvalue()


def test_a_decompression_bomb_is_refused_before_decoding(client):
    session_id = _session(client)
    response = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        data={"water_color": "green", "odor": "none"},
        files={"photo": ("bomb.png", _png(20_000, 20_000), "image/png")},
    )
    assert response.status_code == 422
    assert "megapixel" in response.json()["detail"]


def test_a_large_photo_is_kept_at_most_2560_px(client, tmp_path):
    from app.core.config import get_settings

    session_id = _session(client)
    buf = io.BytesIO()
    Image.new("RGB", (4000, 3000), (20, 120, 60)).save(buf, "JPEG")
    response = client.post(
        f"/api/v1/sessions/{session_id}/evidence",
        data={"water_color": "green", "odor": "none"},
        files={"photo": ("big.jpg", buf.getvalue(), "image/jpeg")},
    )
    assert response.status_code == 201
    stored = get_settings().upload_dir / response.json()["photo_url"].removeprefix("/uploads/")
    assert max(Image.open(stored).size) <= 2560


@pytest.mark.parametrize("sub", ["risk", "indices", "evidence"])
def test_parts_of_an_unknown_session_are_404(client, sub):
    assert client.get(f"/api/v1/sessions/{uuid4()}/{sub}").status_code == 404


def test_a_window_before_sentinel_2_is_refused_early(client):
    body = {
        "new_water_body": {"name": "Old Lake", "geometry": _square()},
        "start_date": "2014-01-01",
        "end_date": "2014-01-20",
    }
    response = client.post("/api/v1/sessions", json=body)
    assert response.status_code == 422
    assert "Sentinel-2 images start" in response.json()["detail"]


def test_api_responses_are_not_sniffed_or_framed(client):
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_snap_skips_a_patch_too_small_to_assess():
    occurrence = np.zeros((40, 40), dtype=np.uint8)
    occurrence[20, 20] = 100  # one 30 m pixel: 900 m², under the 1,000 m² minimum
    transform = Affine(0.00027, 0, 73.0, 0, -0.00027, 33.01)
    lon, lat = transform @ (20.5, 20.5)
    with pytest.raises(surface_water.NoSurfaceWaterError):
        surface_water.snap_from_occurrence(occurrence, transform, lon, lat)


def test_an_outline_across_the_180_meridian_is_refused(client):
    ring = [[179.99, 0], [-179.99, 0], [-179.99, 0.01], [179.99, 0.01], [179.99, 0]]
    response = client.post(
        "/api/v1/water-bodies",
        json={"name": "Dateline", "geometry": {"type": "Polygon", "coordinates": [ring]}},
    )
    assert response.status_code == 422
    assert "180° meridian" in response.json()["detail"][0]["msg"]


def test_the_risk_of_a_run_with_no_score_yet_is_null_not_404(client):
    """The web proxy (frontend/proxy.ts) reads /risk to tell a missing assessment (404) from one
    that exists; a run that is still processing or failed must answer 200 with null."""
    from uuid import UUID

    from sqlmodel import Session, delete

    from app.core.database import get_engine
    from app.models.risk_assessment import RiskAssessment
    from app.models.session import MonitoringSession, SessionStatus

    session_id = UUID(_session(client))
    for status in (SessionStatus.PROCESSING, SessionStatus.FAILED):
        with Session(get_engine()) as db:
            db.exec(delete(RiskAssessment).where(RiskAssessment.session_id == session_id))
            sess = db.get(MonitoringSession, session_id)
            sess.status = status
            db.add(sess)
            db.commit()
        response = client.get(f"/api/v1/sessions/{session_id}/risk")
        assert response.status_code == 200 and response.json() is None


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("33.6950, 73.3050", "33.705°N · 73.305°E"),  # the tap point: replaced by the centre
        ("33.69°N · 73.30°E", "33.705°N · 73.305°E"),
        ("Rawal Lake (33.69°N · 73.30°E)", "Rawal Lake"),  # the card adds the centre itself
        ("Rawal Lake", "Rawal Lake"),
    ],
)
def test_a_name_made_of_coordinates_names_the_outline_centre(client, typed, stored):
    body = {"name": typed, "geometry": _square(73.3, 33.7, 0.01)}
    created = client.post("/api/v1/water-bodies", json=body).json()
    assert created["name"] == stored
    session = client.post(
        "/api/v1/sessions", json={"new_water_body": {"name": typed, "geometry": body["geometry"]}}
    ).json()
    assert client.get(f"/api/v1/sessions/{session['id']}").json()["water_body"]["name"] == stored
