"""API tests for the evidence and report endpoints."""

from __future__ import annotations

import re
import time
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


def _create_session(client: TestClient, polygon: dict) -> str:
    response = client.post(
        "/api/v1/sessions",
        json={
            "new_water_body": {"name": "Evidence Lake", "geometry": polygon},
            "max_cloud_cover": 30,
        },
    )
    assert response.status_code == 201
    sid = response.json()["id"]
    for _ in range(30):
        if client.get(f"/api/v1/sessions/{sid}").json()["status"] == "complete":
            return sid
        time.sleep(0.1)
    raise AssertionError("session did not complete")


def _photo_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 32), (10, 90, 120)).save(buf, format="JPEG")
    return buf.getvalue()


def test_submit_evidence_updates_risk(client: TestClient, sample_polygon):
    sid = _create_session(client, sample_polygon)
    baseline = client.get(f"/api/v1/sessions/{sid}").json()
    baseline_score = baseline["risk"]["score"]

    files = {"photo": ("photo.jpg", _photo_bytes(), "image/jpeg")}
    data = {
        "payload": (
            '{"water_color": "green", "odor": "rotten", "algae_present": true, '
            '"dead_fish_count": 6, "rainfall_mm": 20.0, "complaints_count": 3}'
        )
    }
    submit = client.post(f"/api/v1/sessions/{sid}/evidence", data=data, files=files)
    assert submit.status_code == 201
    assert submit.json()["photo_url"]

    # Rescoring happens via BackgroundTasks; poll briefly.
    for _ in range(30):
        detail = client.get(f"/api/v1/sessions/{sid}").json()
        if detail["status"] == "complete" and detail["risk"]["score"] != baseline_score:
            break
        time.sleep(0.1)
    assert detail["risk"]["score"] >= baseline_score


def test_report_download_returns_pdf(client: TestClient, sample_polygon):
    sid = _create_session(client, sample_polygon)
    response = client.get(f"/api/v1/sessions/{sid}/report")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    content_disposition = response.headers.get("content-disposition", "")
    assert re.search(r'filename="aqualens-analysis-\d{8}\.pdf"', content_disposition)
    assert response.content.startswith(b"%PDF")


def test_an_unchanged_report_is_served_from_cache_and_revalidates(
    client: TestClient, sample_polygon
):
    sid = _create_session(client, sample_polygon)
    first = client.get(f"/api/v1/sessions/{sid}/report")
    assert first.status_code == 200 and first.headers["x-aqualens-report"] == "rendered"
    again = client.get(f"/api/v1/sessions/{sid}/report")
    assert again.headers["x-aqualens-report"] == "cached"
    assert again.content == first.content and again.headers["etag"] == first.headers["etag"]
    # A browser that already holds this version downloads nothing.
    unchanged = client.get(
        f"/api/v1/sessions/{sid}/report", headers={"If-None-Match": first.headers["etag"]}
    )
    assert unchanged.status_code == 304 and unchanged.content == b""
    # Weak validators, lists and "*" revalidate too; another version does not.
    etag = first.headers["etag"]
    for header in (f"W/{etag}", f'"other", {etag}', "*"):
        revalidated = client.get(
            f"/api/v1/sessions/{sid}/report", headers={"If-None-Match": header}
        )
        assert revalidated.status_code == 304, header
    other = client.get(f"/api/v1/sessions/{sid}/report", headers={"If-None-Match": '"other"'})
    assert other.status_code == 200


def test_new_evidence_renders_a_new_report(client: TestClient, sample_polygon):
    sid = _create_session(client, sample_polygon)
    first = client.get(f"/api/v1/sessions/{sid}/report")
    payload = (
        '{"water_color": "green", "odor": "rotten", "algae_present": true, '
        '"dead_fish_count": 6, "rainfall_mm": 20.0, "complaints_count": 3}'
    )
    submit = client.post(f"/api/v1/sessions/{sid}/evidence", data={"payload": payload})
    assert submit.status_code == 201
    for _ in range(30):
        if client.get(f"/api/v1/sessions/{sid}").json()["status"] == "complete":
            break
        time.sleep(0.1)
    after = client.get(f"/api/v1/sessions/{sid}/report")
    assert after.headers["x-aqualens-report"] == "rendered"
    assert after.headers["etag"] != first.headers["etag"]
