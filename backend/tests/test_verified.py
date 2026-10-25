"""The public /verified endpoint: this build's Earth Truth result on the bundled scenes."""

from __future__ import annotations

import json

from app.science import version as science_version
from app.science.golden import load_sites
from app.services import verification


def test_snapshot_runs_the_harness_on_every_reference_scene():
    snap = verification.earth_truth_snapshot()
    assert len(snap["sites"]) == len(load_sites())
    assert snap["status"] in {"pass", "known", "moved", "fail"}
    json.dumps(snap, allow_nan=False)  # skipped checks (NaN) are serialised as null
    known = [i for s in snap["sites"] for i in s["invariants"] if i["known"]]
    assert all(not i["passed"] and i["reason"] for i in known)
    assert snap["summary"]["new_violations"] == []


def test_api_reports_build_truth_restatements_and_sources(client):
    body = client.get("/api/v1/verified").json()
    assert body["build"]["science_version"] == science_version.SCIENCE_VERSION
    assert body["earth_truth"]["summary"]["sites"] == len(load_sites())
    assert body["restatements"] == {"total": 0, "latest": []}
    names = {s["name"] for s in body["sources"]}
    assert "Copernicus Sentinel-2 L2A" in names
    site = body["earth_truth"]["sites"][0]
    assert {"lon", "lat", "item_id", "invariants", "processing_baseline"} <= site.keys()


def test_every_dataset_the_code_reads_is_credited():
    """A source used by the product but missing from the page (QA doc 27, L16) fails here."""
    from urllib.parse import urlparse

    from app.services import drivers, surface_water

    urls = " ".join(s["url"] for s in verification.DATA_SOURCES)
    for collection in (
        "sentinel-2-l2a",
        surface_water.COLLECTION,
        drivers.LANDSAT,
        drivers.WORLDCOVER,
    ):
        assert f"/dataset/{collection}" in urls, collection
    assert urlparse(drivers.POWER_URL).hostname in urls
    assert "nominatim" in urls  # the map's place search


def test_build_info_prefers_deploy_metadata(monkeypatch):
    monkeypatch.setenv("AQUALENS_VERSION", "1.1.0")
    monkeypatch.setenv("AQUALENS_REVISION", "abc1234")
    info = verification.build_info()
    assert info["version"] == "1.1.0" and info["revision"] == "abc1234"


def test_unstamped_local_builds_show_the_package_version(monkeypatch):
    monkeypatch.setenv("AQUALENS_VERSION", "dev")  # the Dockerfile's defaults
    monkeypatch.setenv("AQUALENS_REVISION", "unknown")
    info = verification.build_info()
    assert info["version"] == verification.__version__ and info["revision"] is None


def test_api_reports_noaa_lab_truth(client):
    lab = client.get("/api/v1/verified").json()["lab_truth"]
    assert lab["overall"]["n"] >= 100 and -1 <= lab["overall"]["spearman_rho"] <= 1
    assert lab["first_sample"] < lab["last_sample"]
    assert set(lab["by_era"]) == {"before 04.00", "04.00 onwards (offset)"}
    assert {"median_bias_ug_l", "who_band_agreement"} <= set(lab["overall"]["chla_estimate"])
    level = lab["overall"]["risk_level"]
    assert level["alert_level_1_or_above"] + level["below_alert_level_1"] == lab["overall"]["n"]
    assert 0 <= level["of_those_flagged_medium_or_high_anyway"] <= level["below_alert_level_1"]


def test_verified_publishes_the_planner_calibration(client):
    from app.services import planner

    cal = client.get("/api/v1/verified").json()["lab_truth"]["planner_calibration"]
    assert round(cal["sigma_at_look_points"], 1) == planner.SIGMA_DEFAULT
    assert cal["drift_points_per_day"] == planner.DRIFT_PER_DAY
    assert cal["look_n"] >= 100 and "chlorophyll" in cal["component"]


def test_lifecycle_is_served_from_the_daily_report_or_says_it_is_not_built(client, monkeypatch):
    from app.services import lifecycle_status

    monkeypatch.setattr(lifecycle_status, "latest", lambda: None)
    r = client.get("/api/v1/verified/lifecycle")
    assert r.status_code == 503 and "not been built" in r.json()["detail"]
    assert r.headers["cache-control"] == "public, max-age=60"
    doc = {
        "generated_at": "2026-10-25T12:00:00Z",
        "project_url": "https://g/aqualens",
        "job_url": "https://g/jobs/7",
        "main": {
            "sha": "abc",
            "status": "success",
            "url": None,
            "green_since": None,
            "failing_issue": None,
        },
        "release": None,
        "production": {"deployed": False},
        "stages": [
            {
                "id": "plan",
                "result": "none",
                "last_run_at": None,
                "facts": ["Upstream Watch: not run yet"],
                "links": [],
            }
        ],
        "inbox": {"url": None, "updated_at": None, "items": []},
        "incidents": [],
        "pipelines_footprint": [],
        "jobs_scanned": 0,
    }
    monkeypatch.setattr(lifecycle_status, "latest", lambda: doc)
    r = client.get("/api/v1/verified/lifecycle")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "public, max-age=300"
    assert r.json()["stages"][0]["facts"] == ["Upstream Watch: not run yet"]
    assert r.json()["job_url"] == "https://g/jobs/7"


def test_a_lifecycle_report_of_another_shape_is_a_503_not_a_500(client, monkeypatch):
    from app.services import lifecycle_status

    monkeypatch.setattr(lifecycle_status, "latest", lambda: {"stages": "not a list", "main": {}})
    r = client.get("/api/v1/verified/lifecycle")
    assert r.status_code == 503 and "could not be read" in r.json()["detail"]
    assert r.headers["cache-control"] == "public, max-age=60"
