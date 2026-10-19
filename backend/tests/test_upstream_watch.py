"""Offline tests for Upstream Watch's report logic (no STAC, no GitLab)."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pytest
from affine import Affine
from rasterio.crs import CRS

from app.science import invariants as inv
from app.science import upstream_watch as uw
from app.science.scene import Grid, SceneCut
from app.science.upstream_watch import (
    KNOWN_BASELINES,
    LiveResult,
    build_report,
    fingerprint,
    issue_body,
    reference_for,
    scene_diagnostics,
    watched_sites,
)
from app.services.confidence import assess
from app.services.indices import compute_all
from app.services.satellite.base import BandStack, NoClearViewError


def _fail(name: str, value: float) -> inv.InvariantResult:
    return inv.InvariantResult(name, False, value, 0.03, "test")


def _ok(name: str) -> inv.InvariantResult:
    return inv.InvariantResult(name, True, 0.01, 0.03, "test")


def test_watched_sites_are_unique_places_named_without_year():
    sites = watched_sites()
    ids = [s.id for s in sites]
    assert len(ids) == len(set(ids))
    assert all(not i[-4:].isdigit() for i in ids)
    assert "rawal" in ids and "erie_central" in ids


def test_healthy_when_all_pass_and_baselines_known():
    results = [
        LiveResult(
            "erie_central", "S2X", "2026-10-07", "05.11", 10.0, "low", [_ok("dark_water_nir_p10")]
        )
    ]
    report = build_report(results, {"05.11": 4})
    assert report["healthy"] and report["new_baselines"] == []


def test_unknown_baseline_alone_makes_the_watch_unhealthy():
    results = [
        LiveResult(
            "erie_central", "S2X", "2026-10-07", "05.14", 10.0, "low", [_ok("dark_water_nir_p10")]
        )
    ]
    report = build_report(results, {"05.14": 9})
    assert not report["healthy"] and report["new_baselines"] == ["05.14"]
    assert "05.14" not in KNOWN_BASELINES


def test_skipped_site_is_not_a_failure():
    results = [
        LiveResult("atitlan", None, None, None, skipped="no scene with <20% cloud"),
        LiveResult("rawal", "S2Y", "2026-10-08", "05.11", 12.0, "low", [_ok("dark_water_nir_p10")]),
    ]
    report = build_report(results, {"05.11": 3})
    assert report["healthy"]
    assert "skipped: no scene" in issue_body(report)


def test_fingerprint_depends_on_what_fails_not_on_values():
    a = [
        LiveResult(
            "rawal", "S2A", "d", "05.11", 30.0, "medium", [_fail("dark_water_nir_p10", 0.15)]
        )
    ]
    b = [
        LiveResult(
            "rawal", "S2B", "d2", "05.11", 31.0, "medium", [_fail("dark_water_nir_p10", 0.12)]
        )
    ]
    c = [LiveResult("rawal", "S2B", "d2", "05.11", 31.0, "medium", [_fail("water_swir_p50", 0.12)])]
    assert fingerprint(a, []) == fingerprint(b, [])
    assert fingerprint(a, []) != fingerprint(c, [])
    assert fingerprint(a, []) != fingerprint(a, ["05.14"])


def test_issue_body_is_evidence_only_and_quotes_values():
    results = [
        LiveResult(
            "rawal",
            "S2Y",
            "2026-10-08",
            "05.14",
            34.0,
            "medium",
            [_fail("dark_water_nir_p10", 0.158)],
        )
    ]
    body = issue_body(build_report(results, {"05.14": 1}))
    assert "0.158 / 0.030" in body
    assert "does not\ndiagnose" in body or "does not diagnose" in body.replace("\n", " ")
    assert "New baselines never checked by Earth Truth" in body


def test_a_lake_under_cloud_takes_the_next_clear_scene_and_is_never_a_failure():
    """Science 1.1.0 refuses a scene with no clear view; the watch moves on, like production."""

    def read(item):
        if item == "clouded":
            raise NoClearViewError("no clear pixel")
        return f"stack:{item}"

    assert uw.first_clear(["clouded", "clear", "older"], read) == ("clear", "stack:clear")
    assert uw.first_clear(["clouded", "clouded"], read) is None
    with pytest.raises(ValueError):  # a real error is not swallowed
        uw.first_clear(["x"], lambda item: (_ for _ in ()).throw(ValueError("boom")))


def _scene(baseline: str, *, water: bool = True) -> tuple[SceneCut, BandStack]:
    """20x20 pixels: B08 DN 1,200 except 40 pixels at the 1,000 DN floor; B11 DN 1,100."""
    shape = (20, 20)
    grid = Grid(shape, Affine(10.0, 0.0, 500000.0, 0.0, -10.0, 4000000.0), CRS.from_epsg(32636))
    b08 = np.full(shape, 1200, dtype=np.uint16)
    b08.flat[:40] = 1000
    b11 = np.full(shape, 1100, dtype=np.uint16)
    props = {"s2:processing_baseline": baseline, "platform": "sentinel-2a"}
    cut = SceneCut("S2TEST", props, {}, {"B08": b08, "B11": b11}, {"B08": grid, "B11": grid})

    def flat(value: float) -> np.ndarray:
        return np.full(shape, value)

    stack = BandStack(
        blue=flat(0.05),
        green=flat(0.06 if water else 0.01),
        red=flat(0.04),
        red_edge=flat(0.045),
        nir=np.maximum(b08 - 1000.0, 0.0) / 10_000 if water else flat(0.05),
        swir=np.maximum(b11 - 1000.0, 0.0) / 10_000,
        valid_mask=np.ones(shape, dtype=bool),
    )
    return cut, stack


def _diagnose(baseline: str, *, water: bool = True) -> dict[str, Any]:
    cut, stack = _scene(baseline, water=water)
    bundle = compute_all(stack)
    return scene_diagnostics(cut, stack, bundle, assess(stack, bundle))


def test_scene_diagnostics_reports_the_raw_b08_floor_and_clipped_share():
    d = _diagnose("05.13")
    floor = d["b08_dn_floor"]
    assert (floor["min"], floor["p1"], floor["p50"]) == (1000.0, 1000.0, 1200.0)
    assert floor["p10"] == pytest.approx(1180.0)
    assert d["b11_dn_floor"]["min"] == 1100.0
    assert d["clipped_water_fraction"] == pytest.approx(0.1)
    assert d["indices"]["water_pixels"] == 400
    assert d["indices"]["NDCI"] == pytest.approx(0.005 / 0.085)
    assert set(d["confidence"]) == set(uw.CONFIDENCE_FIELDS)


def test_scene_diagnostics_records_the_offset_applied_per_baseline():
    assert _diagnose("03.00")["offset_dn_applied"] == 0.0
    assert _diagnose("03.00")["clipped_water_fraction"] == 0.0
    assert _diagnose("05.13")["offset_dn_applied"] == -1000.0


def test_scene_diagnostics_without_water_gives_nulls_not_errors():
    d = _diagnose("05.13", water=False)
    assert d["b08_dn_floor"]["min"] is None and d["clipped_water_fraction"] is None
    assert d["nir_percentiles"]["p10"] is None


def test_report_is_strict_json_when_diagnostics_hold_nan():
    diag = {
        "indices": {"NDCI": np.float32("nan")},
        "swir_p50": float("nan"),
        "ok": np.float32(0.5),
    }
    result = LiveResult("rawal", "S2Y", "2026-10-08", "05.13", 1.0, "low", [], diagnostics=diag)
    text = json.dumps(build_report([result], {"05.13": 1}), allow_nan=False)
    site = json.loads(text)["sites"][0]
    assert site["diagnostics"] == {"indices": {"NDCI": None}, "swir_p50": None, "ok": 0.5}


def test_diagnostics_table_is_added_and_the_fingerprint_is_unchanged():
    args = ("winam_gulf", "S2A", "2026-10-14", "05.13", 46.2, "medium")
    failing = [_fail("dark_water_nir_p10", 0.0402)]
    bare = LiveResult(*args, failing)
    rich = LiveResult(*args, failing, diagnostics=_diagnose("05.13"))
    before, after = build_report([bare], {"05.13": 1}), build_report([rich], {"05.13": 1})
    assert before["fingerprint"] == after["fingerprint"] == fingerprint([bare], [])
    body = issue_body(after)
    assert f"fingerprint: `{before['fingerprint']}`" in body
    assert "| Site | Baseline | B08 DN min / p10 |" in body
    assert "| winam_gulf | 05.13 | 1000 / 1180 | 0.100 |" in body
    assert "Diagnostics" not in issue_body(before)


def test_a_result_without_diagnostics_still_builds_a_report_and_body():
    ok = [_ok("dark_water_nir_p10")]
    result = LiveResult("rawal", "S2Y", "2026-10-08", "05.13", 12.0, "low", ok)
    report = build_report([result], {"05.13": 3})
    assert report["sites"][0]["diagnostics"] == {}
    assert "Diagnostics" not in issue_body(report)


def test_reference_for_reads_matching_entries_and_degrades_to_none(tmp_path):
    path = tmp_path / "expectations.json"
    entry = {"score": 40.0, "level": "medium", "indices": {"NDCI": 0.1}, "water_fraction": 1.0}
    path.write_text(json.dumps({"sites": {"rawal_2025": entry, "rawal_town_2025": {}}}))
    found = reference_for("rawal", path)
    assert found == {"rawal_2025": entry}
    assert reference_for("nowhere", path) is None
    assert reference_for("rawal", tmp_path / "missing.json") is None


def test_the_issue_shows_the_picture_of_each_failing_lake_and_names_the_go_ahead():
    results = [
        LiveResult(
            "rawal",
            "S2A_X",
            "2026-10-08",
            "05.14",
            34.0,
            "medium",
            [_fail("dark_water_nir_p10", 0.158)],
        ),
        LiveResult(
            "taihu", "S2B_Y", "2026-10-09", "05.13", 25.0, "low", [_ok("dark_water_nir_p10")]
        ),
    ]
    report = build_report(results, {"05.14": 1})
    assert [s["site"] for s in uw.picture_sites(report)] == ["rawal"]
    body = issue_body(report, {"rawal": "![rawal](/uploads/abc/rawal.jpg)"})
    assert "**rawal** · 2026-10-08 · baseline 05.14" in body
    assert "![rawal](/uploads/abc/rawal.jpg)" in body
    assert "moves this issue to **In progress**" in body
    assert "What the satellite saw" not in issue_body(report)  # notes repeat no pictures


def test_the_upload_body_is_one_file_part():
    body, ctype = uw.multipart("file", "rawal.jpg", b"\xff\xd8jpg", "image/jpeg")
    boundary = ctype.split("boundary=")[1]
    assert body.startswith(f"--{boundary}\r\n".encode()) and body.endswith(
        f"--{boundary}--\r\n".encode()
    )
    assert b'name="file"; filename="rawal.jpg"' in body and b"\xff\xd8jpg" in body


def test_the_analyst_is_found_by_its_catalog_name():
    nodes = [
        {"id": "gid://gitlab/Ai::Catalog::ItemConsumer/11", "item": {"name": "AquaLens · Science Triage"}},
        {"id": "gid://gitlab/Ai::Catalog::ItemConsumer/12", "item": {"name": "AquaLens · Upstream Analyst"}},
    ]  # fmt: skip
    assert uw.analyst_consumer(nodes) == 12
    assert uw.analyst_consumer(nodes[:1]) is None
