"""Offline tests for the Outside Check (no GitHub, no STAC, no GitLab)."""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

import pytest

from app.science import outside_check as oc

FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "outside"
    / "planetary_explorer_vision_tools_cadb0b0.py.txt"
)
NAMES = ["_sample_cog_sync", "_sample_reflectance_at_point"]


def _target(**over: Any) -> oc.Target:
    base: dict[str, Any] = {
        "name": "planetary-explorer",
        "repo": "microsoft/Planetary-Explorer",
        "path": "planetary-explorer/container-app/agents/vision_tools.py",
        "ref": "cadb0b0",
        "default_branch": "main",
        "functions": NAMES,
        "entry": "_sample_reflectance_at_point",
        "bands": ["B03", "B04", "B08"],
        "points": [
            {"label": "Margalla Hills (forest)", "lat": 33.745, "lon": 73.060},
            {"label": "Rawal Lake (water)", "lat": 33.705, "lon": 73.130},
        ],
        "old_item": "S2B_OLD",
        "mgrs_tile": "43SCT",
        "lon": 73.10,
        "lat": 33.72,
    }
    base.update(over)
    return oc.Target(**base)


def _feature(item: str, baseline: str, date: str) -> dict[str, Any]:
    return {
        "id": item,
        "properties": {"datetime": f"{date}T05:48:21Z", "s2:processing_baseline": baseline},
        "assets": {
            b: {"href": f"https://x.blob.core.windows.net/{item}/{b}.tif"}
            for b in ("B03", "B04", "B08")
        },
    }


# Raw DN per (point, band): the forest and the lake, as read on 43SCT (doc 31 §2b), rounded.
RAW = {
    (33.745, "B03"): 1800.0, (33.745, "B04"): 1600.0, (33.745, "B08"): 4400.0,  # forest, 05.13
    (33.705, "B03"): 1300.0, (33.705, "B04"): 1180.0, (33.705, "B08"): 1131.0,  # lake, 05.13
}  # fmt: skip


def _in_process(code: str) -> dict[str, Any]:
    """The extracted functions in this process (tests only; production runs them in a child)."""
    from typing import Optional

    ns: dict[str, Any] = {
        "math": math,
        "logger": logging.getLogger("t"),
        "Any": Any,
        "Dict": dict,
        "List": list,
        "Optional": Optional,
    }
    exec(compile(code, "fixture", "exec"), ns)
    return ns


def _their_functions(scale: float = 1.0, fail: bool = False) -> Any:
    """Their entry function with the raster read replaced by fixed raw DN (no network)."""
    ns = _in_process(oc.extract(FIXTURE.read_text(), NAMES))

    def fake_cog(cog_url: str, latitude: float, longitude: float, band: int = 1, **_: Any) -> dict:
        if fail:
            return {"value": None, "error": "read failed"}
        key = (round(latitude, 3), cog_url.rsplit("/", 1)[-1].removesuffix(".tif"))
        return {"value": RAW[key] * scale}

    ns["_sample_cog_sync"] = fake_cog
    return ns["_sample_reflectance_at_point"]


def test_extract_pulls_only_the_named_functions_verbatim():
    source = FIXTURE.read_text()
    code = oc.extract(source, NAMES)
    assert code.startswith("def _sample_cog_sync(") and "def _sample_reflectance_at_point(" in code
    assert "scaled = raw * 0.0001 if raw > 100 else raw" in code  # their conversion, untouched
    assert "logger = " not in code  # module-level code is left out
    with pytest.raises(ValueError, match="not found"):
        oc.extract(source, ["_no_such_function"])


def test_their_formula_differs_from_the_esa_rule_by_the_offset_on_a_baseline_05_scene():
    scene = oc.run_scene(_their_functions(), _feature("S2C_NEW", "05.13", "2026-10-16"), _target())
    assert scene["offset_dn"] == -1000
    lake = scene["points"]["Rawal Lake (water)"]
    assert lake["bands"]["B08"] == {
        "raw": 1131.0,
        "theirs": 0.1131,
        "ours": 0.0131,
        "difference": 0.1,
    }
    # Their deep water reads brighter in near-infrared than the limit; the ESA value is under it.
    assert lake["nir_theirs"] > oc.DARK_WATER_NIR_MAX > lake["nir_ours"]
    forest = scene["points"]["Margalla Hills (forest)"]
    assert forest["ndvi_theirs"] == pytest.approx((0.44 - 0.16) / (0.44 + 0.16), abs=1e-6)
    assert forest["ndvi_ours"] == pytest.approx((0.34 - 0.06) / (0.34 + 0.06), abs=1e-6)
    assert oc.verdict(scene) is True
    assert oc.uniform_difference(scene) == 0.1 and oc.returns_raw_over_10000(scene)
    assert len(oc.readings(scene)) == 6


def test_no_difference_on_a_scene_before_the_offset():
    # The same points as 03.00 DN, without the +1000.
    scene = oc.run_scene(
        _their_functions(scale=0.25), _feature("S2B_OLD", "03.00", "2021-11-06"), _target()
    )
    assert scene["offset_dn"] == 0
    assert all(r["difference"] == 0 for r in oc.readings(scene))
    assert oc.verdict(scene) is False


def test_a_scene_nobody_could_read_is_unread_not_a_verdict():
    scene = oc.run_scene(
        _their_functions(fail=True), _feature("S2C_NEW", "05.13", "2026-10-16"), _target()
    )
    assert oc.readings(scene) == [] and oc.verdict(scene) is None
    assert scene["points"]["Rawal Lake (water)"]["error"] == "Could not sample"
    report = oc.build_report(_target(), "h", "h", [scene])
    assert report["defect"] is None and report["unread"] == ["S2C_NEW"]
    assert report["defect_on"] == []
    body = oc.issue_body(report, _target())
    assert "Finding: **unread**" in body and "0 readings" in body and "not read" in body


def _report(head_hash: str | None = "same") -> tuple[dict[str, Any], oc.Target]:
    target = _target()
    old = oc.run_scene(
        _their_functions(scale=0.25), _feature("S2B_OLD", "03.00", "2021-11-06"), target
    )
    new = oc.run_scene(_their_functions(), _feature("S2C_NEW", "05.13", "2026-10-16"), target)
    code_hash = oc.function_hash(oc.extract(FIXTURE.read_text(), NAMES))
    head = code_hash if head_hash == "same" else head_hash
    return oc.build_report(target, code_hash, head, [old, new]), target


def test_the_report_names_the_scene_the_defect_shows_on_and_whether_it_is_still_at_head():
    report, _ = _report()
    assert report["defect"] is True and report["defect_on"] == ["S2C_NEW"]
    assert report["unread"] == [] and report["still_at_head"] is True
    report, _ = _report(head_hash="other")
    assert report["still_at_head"] is False
    report, _ = _report(head_hash=None)
    assert report["still_at_head"] is None


def test_every_draft_statement_is_derived_from_the_numbers():
    report, target = _report()
    draft = oc.draft_upstream(report, target)
    assert "differs from the ESA value by +0.1000 on every one of the 6 readings" in draft
    assert "That is the baseline offset: 1000 DN, or 0.1 in reflectance" in draft
    assert "the function's reflectance equals `raw / 10000`" in draft
    assert "agree on all 6 readings" in draft  # the 03.00 scene
    assert "near-infrared reflectance 0.113" in draft and "the ESA value is 0.013" in draft
    assert "Suggested fix:" in draft and "Key it on the item's baseline" in draft
    assert oc.issue_title(report, target) == (
        "Outside check: planetary-explorer reads Sentinel-2 L2A reflectance +0.100 from the ESA "
        "value on baseline 05.13"
    )
    body = oc.issue_body(report, target, job_url="https://gitlab.example/-/jobs/1")
    assert "Finding: **present**" in body and "by +0.1000 on every reading" in body
    assert "| Rawal Lake (water) | B08 | 1131 | 0.1131 | 0.0131 | 0.1000 |" in body
    assert "child process with no token" in body
    assert f"<!-- fingerprint:{report['fingerprint']} -->" in body


def test_a_different_defect_gets_no_offset_claims_and_no_fix_suggestion():
    """A reader that is wrong by a different amount per band: the draft states the spread only."""
    report, target = _report()
    new = report["scenes"][1]
    for i, row in enumerate(oc.readings(new)):
        row["theirs"] = round(row["ours"] + 0.06 + 0.01 * i, 4)
        row["difference"] = round(row["theirs"] - row["ours"], 4)
    draft = oc.draft_upstream(report, target)
    assert "on every one of" not in draft and "That is the baseline offset" not in draft
    assert "equals `raw / 10000`" not in draft and "Suggested fix" not in draft
    assert oc.uniform_difference(new) is None
    assert "differs from the ESA value by +0.0600 to +0.1100" in oc.finding(report)
    assert oc.issue_title(report, target).endswith("differs from the ESA value")


def test_fingerprint_follows_the_function_source_not_the_scenes():
    target = _target()
    a = oc.fingerprint(target, oc.function_hash("def f():\n    return 1\n"))
    b = oc.fingerprint(target, oc.function_hash("def f():\n    return 2\n"))
    assert a != b and a == oc.fingerprint(target, oc.function_hash("def f():\n    return 1\n"))


def test_a_recorded_decision_covers_only_the_same_function(tmp_path):
    report, target = _report()
    key = f"{target.repo}:{target.path}"
    decisions = {
        "outside": {key: {"function_hash": report["function_hash"], "upstream": "https://x/1"}}
    }
    path = tmp_path / "watch_decisions.json"
    path.write_text(json.dumps(decisions))
    assert oc.known_decision(report, oc.load_known_outside(path))["upstream"] == "https://x/1"
    decisions["outside"][key]["function_hash"] = "changed"
    path.write_text(json.dumps(decisions))
    assert oc.known_decision(report, oc.load_known_outside(path)) is None
    assert oc.load_known_outside(tmp_path / "missing.json") == {}


def test_their_code_runs_in_a_child_process_that_sees_no_token(monkeypatch):
    monkeypatch.setenv("GITLAB_TOKEN", "secret-token")
    monkeypatch.setenv("CI_JOB_TOKEN", "secret-job")
    code = (
        "def entry(features, lat, lng, bands):\n"
        "    import os\n"
        "    return {'values': {b: {'raw': 1234.0, 'reflectance': 0.1234} for b in bands},\n"
        "            'token': os.environ.get('GITLAB_TOKEN'), 'job': os.environ.get('CI_JOB_TOKEN'),\n"
        "            'path': bool(os.environ.get('PATH')), 'item_id': features[0]['id']}\n"
    )
    sample = oc.isolated_sampler(code, "stub.py", "entry")
    out = sample([{"id": "S2X"}], 1.0, 2.0, ["B04"])
    assert out["token"] is None and out["job"] is None and out["path"] is True
    assert out["item_id"] == "S2X" and out["values"]["B04"]["raw"] == 1234.0
    assert "GITLAB_TOKEN" not in oc.scrubbed_env({"GITLAB_TOKEN": "x", "PATH": "/bin", "CI": "1"})


def test_a_crashing_or_silent_target_is_an_error_answer_not_a_crash():
    crash = oc.isolated_sampler(
        "def entry(f, a, b, c):\n    raise RuntimeError('boom')\n", "s", "entry"
    )
    out = crash([{"id": "x"}], 0, 0, ["B04"])
    assert out["values"] == {} and "boom" in out["error"]
    silent = oc.isolated_sampler("def entry(f, a, b, c):\n    print('not json')\n", "s", "entry")
    out = silent([{"id": "x"}], 0, 0, ["B04"])
    assert out["values"] == {} and "no JSON" in out["error"]


def test_one_broken_target_does_not_stop_the_others_and_the_run_ends_non_zero(tmp_path, capsys):
    good, bad = _target(), _target(name="broken", repo="x/y", path="z.py")
    reports = {good.name: _report()[0]}

    def check(target: oc.Target, client: Any) -> dict[str, Any]:
        if target.name == "broken":
            raise ValueError("functions not found: ['_sample']")
        return reports[target.name]

    filed: list[str] = []
    code = oc.run(
        [bad, good],
        client=None,
        report_dir=tmp_path,
        file_issues=True,
        known={},
        job_url=None,
        check=check,
        file=lambda r, t, u: filed.append(t.name) or "https://gitlab.example/-/issues/1",
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "broken: error: functions not found" in out
    assert "planetary-explorer: defect present" in out
    written = json.loads((tmp_path / "report.json").read_text())
    assert [r["target"] for r in written] == ["broken", "planetary-explorer"]
    assert written[0]["error"].startswith("functions not found") and filed == ["planetary-explorer"]
    assert (tmp_path / "planetary-explorer.md").exists()


def test_an_unread_newest_scene_ends_the_run_non_zero_and_files_nothing(tmp_path, capsys):
    target = _target()
    scene = oc.run_scene(
        _their_functions(fail=True), _feature("S2C_NEW", "05.13", "2026-10-16"), target
    )
    report = oc.build_report(target, "h", "h", [scene])
    filed: list[str] = []
    code = oc.run(
        [target],
        None,
        tmp_path,
        file_issues=True,
        known={},
        job_url=None,
        check=lambda t, c: report,
        file=lambda r, t, u: filed.append(t.name) or "x",
    )
    assert code == 1 and filed == [] and "defect unread" in capsys.readouterr().out


def test_a_known_decision_is_reported_and_files_nothing(tmp_path, capsys):
    report, target = _report()
    key = f"{target.repo}:{target.path}"
    known = {key: {"function_hash": report["function_hash"], "upstream": "https://x/1"}}
    filed: list[str] = []
    code = oc.run(
        [target],
        None,
        tmp_path,
        file_issues=True,
        known=known,
        job_url=None,
        check=lambda t, c: report,
        file=lambda r, t, u: filed.append(t.name) or "x",
    )
    assert code == 0 and filed == [] and "known: https://x/1" in capsys.readouterr().out


def test_the_registry_pins_planetary_explorer_at_a_commit():
    [target] = oc.load_registry()
    assert target.repo == "microsoft/Planetary-Explorer" and target.ref.startswith("cadb0b0")
    assert target.entry in target.functions and target.old_item.startswith("S2B_MSIL2A_2021")
    assert {p["label"] for p in target.points} >= {"Rawal Lake (water)"}


def test_a_read_pre_offset_scene_alone_is_unread_not_not_found(tmp_path):
    """Duo on MR 175: the function is right by construction on a 03.00 scene; that says nothing."""
    target = _target()
    old = oc.run_scene(
        _their_functions(scale=0.25), _feature("S2B_OLD", "03.00", "2021-11-06"), target
    )
    newest_unread = oc.run_scene(
        _their_functions(fail=True), _feature("S2C_NEW", "05.13", "2026-10-16"), target
    )
    report = oc.build_report(target, "h", "h", [old, newest_unread])
    assert report["defect"] is None and report["unread"] == ["S2C_NEW"]
    assert "Finding: **unread**" in oc.issue_body(report, target)
    # No clear scene at all in the window: the placeholder is unread too, and the run is non-zero.
    report = oc.build_report(target, "h", "h", [old, oc.no_scene(target)])
    assert report["defect"] is None and report["unread"] == [
        "no clear scene on 43SCT in the last 90 days"
    ]
    body = oc.issue_body(report, target)
    assert (
        "no clear scene on 43SCT" in body and "0 readings" in body and "Finding: **unread**" in body
    )
    assert oc.run([target], None, tmp_path / "noscene", file_issues=True, known={}, job_url=None,
                  check=lambda t, c: report, file=lambda r, t, u: "x") == 1  # fmt: skip
    # A read offset scene that agrees is a real "not found".
    agree = oc.run_scene(
        _their_functions(scale=1.0), _feature("S2C_NEW", "05.13", "2026-10-16"), target
    )
    for row in oc.readings(agree):
        row["theirs"], row["difference"] = row["ours"], 0.0
    assert oc.build_report(target, "h", "h", [old, agree])["defect"] is False
