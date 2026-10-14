"""Offline tests for Upstream Watch's report logic (no STAC, no GitLab)."""

from __future__ import annotations

import pytest

from app.science import invariants as inv
from app.science import upstream_watch as uw
from app.science.upstream_watch import (
    KNOWN_BASELINES,
    LiveResult,
    build_report,
    fingerprint,
    issue_body,
    watched_sites,
)
from app.services.satellite.base import NoClearViewError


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
    """Science 1.2.0 refuses a scene with no clear view; the watch moves on, like production."""

    def read(item):
        if item == "clouded":
            raise NoClearViewError("no clear pixel")
        return f"stack:{item}"

    assert uw.first_clear(["clouded", "clear", "older"], read) == ("clear", "stack:clear")
    assert uw.first_clear(["clouded", "clouded"], read) is None
    with pytest.raises(ValueError):  # a real error is not swallowed
        uw.first_clear(["x"], lambda item: (_ for _ in ()).throw(ValueError("boom")))
