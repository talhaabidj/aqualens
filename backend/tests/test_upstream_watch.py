"""Offline tests for Upstream Watch's report logic (no STAC, no GitLab)."""

from __future__ import annotations

import json
import re
import urllib.parse
from dataclasses import replace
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
    load_known,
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


def _winam(item_id: str, value: float = 0.0402) -> LiveResult:
    failing = [_fail("dark_water_nir_p10", value)]
    return LiveResult("winam_gulf", item_id, "2026-10-14", "05.13", 46.2, "medium", failing)


def _winam_report(item_id: str, value: float = 0.0402) -> dict[str, Any]:
    return build_report([_winam(item_id, value)], {"05.13": 1})


def _errors_only() -> list[LiveResult]:
    """One site that errored and one that passes: unhealthy, but no failing check."""
    ok = [_ok("dark_water_nir_p10")]
    return [
        LiveResult("rawal", None, None, None, error="RuntimeError: boom"),
        LiveResult("taihu", "S2_T", "2026-10-14", "05.13", 25.1, "low", ok),
    ]


def _issue(iid: int, state: str, report: dict[str, Any]) -> dict[str, Any]:
    url = f"https://gitlab.example/issues/{iid}"
    return {"iid": iid, "state": state, "web_url": url, "description": issue_body(report)}


class _FakeGitLab:
    """Stands in for ``uw._api``: serves issues and notes page by page, records the requests."""

    def __init__(
        self, issues: list[dict[str, Any]], notes: dict[int, list[dict[str, Any]]] | None = None
    ) -> None:
        self.issues, self.notes = issues, notes or {}
        self.gets: list[str] = []
        self.posts: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, method: str, path: str, data: dict[str, Any] | None = None) -> Any:
        if method == "POST":
            self.posts.append((path, data or {}))
            return {"iid": 99, "web_url": "https://gitlab.example/issues/99"}
        self.gets.append(path)
        url = urllib.parse.urlsplit(path)
        query = urllib.parse.parse_qs(url.query)
        if url.path.endswith("/notes"):
            rows = self.notes.get(int(url.path.split("/issues/")[1].split("/")[0]), [])
        else:
            state = query["state"][0]
            rows = [i for i in self.issues if state == "all" or i["state"] == state]
        per, page = int(query["per_page"][0]), int(query.get("page", ["1"])[0])
        return rows[(page - 1) * per : page * per]


def _wire(monkeypatch: pytest.MonkeyPatch, fake: _FakeGitLab) -> list[tuple[str, int]]:
    """Point ``file_issue`` at ``fake``; returns the (project, iid) analyst starts."""
    started: list[tuple[str, int]] = []
    monkeypatch.setenv("CI_PROJECT_ID", "42")
    monkeypatch.setattr(uw, "_api", fake)
    monkeypatch.setattr(uw, "picture_markdown", lambda site, geometry: "![p](/uploads/p.jpg)")

    def start(pid: str, iid: int) -> str:
        started.append((pid, iid))
        return "session"

    monkeypatch.setattr(uw, "start_analyst", start)
    return started


def test_scene_key_names_the_failing_scene_and_ignores_values_and_passing_sites():
    passing = [_ok("dark_water_nir_p10")]
    rawal_a = LiveResult("rawal", "S2_A", "d", "05.13", 12.0, "low", passing)
    rawal_b = LiveResult("rawal", "S2_B", "d2", "05.13", 13.0, "low", passing)
    swir = [_fail("water_swir_p50", 0.04)]
    other = LiveResult("winam_gulf", "S2_OLD", "d", "05.13", 1.0, "low", swir)
    base = uw.scene_key([_winam("S2_OLD"), rawal_a], [])
    assert uw.scene_key([_winam("S2_OLD", 0.0451), rawal_b], []) == base
    assert uw.scene_key([_winam("S2_NEW"), rawal_a], []) != base
    assert uw.scene_key([other, rawal_a], []) != base
    assert uw.scene_key([_winam("S2_OLD"), rawal_a], ["05.14"]) != base


def test_scene_key_is_empty_when_nothing_fails_and_no_baseline_is_new():
    results = _errors_only()
    assert uw.scene_key(results, []) == ""
    assert uw.scene_key([], []) == ""
    assert uw.scene_key(results, ["05.14"]) != ""
    assert uw.scene_key([_winam("S2_OLD"), *results], []) != ""


def test_an_error_only_report_has_an_empty_scene_key_and_the_body_has_no_scene_key_part():
    report = build_report(_errors_only(), {"05.13": 2})
    assert not report["healthy"] and report["new_baselines"] == []
    assert report["scene_key"] == ""
    body = issue_body(report)
    assert f"fingerprint: `{report['fingerprint']}`" in body and "scene key" not in body
    assert "RuntimeError: boom" in body


def test_the_report_carries_the_scene_key_next_to_the_unchanged_fingerprint():
    old, new = _winam_report("S2_OLD"), _winam_report("S2_NEW")
    assert old["fingerprint"] == new["fingerprint"] == fingerprint([_winam("S2_OLD")], [])
    assert old["scene_key"] != new["scene_key"] and len(old["scene_key"]) == 12
    marker = f"fingerprint: `{old['fingerprint']}` · scene key: `{old['scene_key']}`"
    assert marker in issue_body(old)


def test_already_reported_finds_the_scene_key_in_any_text():
    report = _winam_report("S2_OLD")
    body, other = issue_body(report), issue_body(_winam_report("S2_NEW"))
    assert uw.already_reported(report["scene_key"], ["unrelated", body])
    assert uw.already_reported(report["scene_key"], ["Still failing.\n\n" + body])
    assert not uw.already_reported(report["scene_key"], ["unrelated", other, ""])
    assert not uw.already_reported(report["scene_key"], [])
    assert not uw.already_reported("", ["scene key: ``", body])


def test_file_issue_posts_nothing_for_a_scene_already_filed_in_a_closed_issue(monkeypatch):
    fake = _FakeGitLab([_issue(9, "closed", _winam_report("S2_OLD"))])
    started = _wire(monkeypatch, fake)
    assert uw.file_issue(_winam_report("S2_OLD", 0.0451)) == "https://gitlab.example/issues/9"
    assert fake.posts == [] and started == []
    assert all("state=all" in g for g in fake.gets if "/notes" not in g)


def test_file_issue_posts_nothing_when_a_note_of_the_open_issue_has_the_scene(monkeypatch):
    first, again = _winam_report("S2_OLD"), _winam_report("S2_NEW")
    note = {"body": "Still failing.\n\n" + issue_body(again)}
    fake = _FakeGitLab([_issue(9, "opened", first)], {9: [{"body": "set status"}, note]})
    _wire(monkeypatch, fake)
    assert uw.file_issue(again) == "https://gitlab.example/issues/9"
    assert fake.posts == []


def test_file_issue_notes_a_new_failing_scene_on_the_open_issue(monkeypatch):
    new = _winam_report("S2_NEW")
    fake = _FakeGitLab([_issue(9, "opened", _winam_report("S2_OLD"))])
    started = _wire(monkeypatch, fake)
    assert uw.file_issue(new) == "https://gitlab.example/issues/9"
    assert [p for p, _ in fake.posts] == ["/projects/42/issues/9/notes"]
    body = fake.posts[0][1]["body"]
    assert body.startswith("Still failing.\n\n") and f"scene key: `{new['scene_key']}`" in body
    assert started == []


def test_file_issue_notes_an_error_only_report_on_the_open_issue_every_time(monkeypatch):
    report = build_report(_errors_only(), {"05.13": 2})
    earlier = {"body": "Still failing.\n\n" + issue_body(report)}
    fake = _FakeGitLab([_issue(9, "opened", report)], {9: [earlier]})
    started = _wire(monkeypatch, fake)
    assert uw.file_issue(report) == "https://gitlab.example/issues/9"
    assert [p for p, _ in fake.posts] == ["/projects/42/issues/9/notes"]
    assert fake.posts[0][1]["body"].startswith("Still failing.\n\n")
    assert not any("/notes" in g for g in fake.gets) and started == []


def test_file_issue_files_an_error_only_report_anew_once_its_issue_is_closed(monkeypatch):
    report = build_report(_errors_only(), {"05.13": 2})
    fake = _FakeGitLab([_issue(9, "closed", report)])
    started = _wire(monkeypatch, fake)
    assert uw.file_issue(report) == "https://gitlab.example/issues/99"
    assert [p for p, _ in fake.posts] == ["/projects/42/issues"] and started == [("42", 99)]
    assert not any("/notes" in g for g in fake.gets)


def test_file_issue_opens_a_new_issue_for_a_new_scene_when_only_a_closed_one_matches(monkeypatch):
    fake = _FakeGitLab([_issue(9, "closed", _winam_report("S2_OLD"))])
    started = _wire(monkeypatch, fake)
    assert uw.file_issue(_winam_report("S2_NEW")) == "https://gitlab.example/issues/99"
    assert [p for p, _ in fake.posts] == ["/projects/42/issues"]
    assert fake.posts[0][1]["title"] == uw.ISSUE_TITLE
    assert started == [("42", 99)]


def test_file_issue_opens_an_issue_when_no_fingerprint_matches(monkeypatch):
    unrelated = _issue(3, "opened", _winam_report("S2_OLD"))
    unrelated["description"] = "no fingerprint here"
    fake = _FakeGitLab([unrelated])
    started = _wire(monkeypatch, fake)
    assert uw.file_issue(_winam_report("S2_OLD")) == "https://gitlab.example/issues/99"
    assert [p for p, _ in fake.posts] == ["/projects/42/issues"] and started == [("42", 99)]


def test_file_issue_reads_every_page_of_the_issue_list(monkeypatch):
    row = {"state": "closed", "web_url": "https://gitlab.example/issues/0", "description": "x"}
    filler = [{**row, "iid": 100 + n} for n in range(100)]
    fake = _FakeGitLab([*filler, _issue(9, "closed", _winam_report("S2_OLD"))])
    _wire(monkeypatch, fake)
    assert uw.file_issue(_winam_report("S2_OLD")) == "https://gitlab.example/issues/9"
    assert fake.posts == []
    assert sum("/issues?" in g for g in fake.gets) == 2


def _winam_today(value=0.040):
    return [
        LiveResult(
            "winam_gulf",
            "S2W",
            "2026-10-14",
            "05.13",
            46.2,
            "medium",
            [_fail("dark_water_nir_p10", value)],
        )
    ]


KNOWN = {
    "winam_gulf:dark_water_nir_p10": {"scene": "S2W", "reason": "a real algal bloom", "issue": 9}
}


def test_a_failure_recorded_as_known_is_reported_as_known_and_files_nothing():
    report = build_report(_winam_today(), {"05.13": 2}, known=KNOWN)
    assert report["healthy"]
    [check] = report["sites"][0]["invariants"]
    assert check["known"] == "a real algal bloom" and check["passed"] is False
    assert "0.040 / 0.030" not in issue_body(report)


def test_a_decision_covers_only_its_scene_and_a_newer_failing_scene_goes_back_to_a_person():
    newer = [replace(_winam_today()[0], item_id="S2W_NEWER", acquired="2026-10-30")]
    report = build_report(newer, {"05.13": 2}, known=KNOWN)
    assert not report["healthy"]
    assert report["sites"][0]["invariants"][0]["known"] is None
    assert "0.040 / 0.030" in issue_body(report)


def test_a_decision_without_a_scene_covers_nothing():
    unscoped = {"winam_gulf:dark_water_nir_p10": {"reason": "a real algal bloom"}}
    assert not build_report(_winam_today(), {"05.13": 2}, known=unscoped)["healthy"]


def test_an_unrecorded_failure_still_makes_the_watch_unhealthy():
    report = build_report(_winam_today(), {"05.13": 2}, known={})
    assert not report["healthy"]
    assert report["sites"][0]["invariants"][0]["known"] is None


def test_a_known_failure_does_not_change_the_fingerprint_of_another_one():
    other = [
        LiveResult("rawal", "S2R", "d", "05.11", 30.0, "medium", [_fail("water_swir_p50", 0.1)])
    ]
    alone = build_report(other, {}, known=KNOWN)
    together = build_report(other + _winam_today(), {}, known=KNOWN)
    assert alone["fingerprint"] == together["fingerprint"]
    assert alone["scene_key"] == together["scene_key"]


def test_the_decisions_file_holds_only_reasoned_decisions():
    known = load_known()
    names = {s.id for s in watched_sites()}
    for key, decision in known.items():
        site, check = key.split(":")
        assert site in names, key
        assert re.fullmatch(r"[a-z0-9_]+", check), key
        assert decision.get("reason") and decision.get("decided_by") and decision.get("date"), key
        assert str(decision.get("scene", "")).startswith("S2"), key  # one Sentinel-2 scene
