"""Offline tests for the Outside Check (no GitHub, no STAC, no GitLab)."""

from __future__ import annotations

import json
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


def _their_functions(scale: float = 1.0) -> dict[str, Any]:
    """Their two functions, with the raster read replaced by fixed raw DN (no network)."""
    code = oc.extract(FIXTURE.read_text(), NAMES)
    namespace = oc.load_functions(code, str(FIXTURE))

    def fake_cog(cog_url: str, latitude: float, longitude: float, band: int = 1, **_: Any) -> dict:
        key = (round(latitude, 3), cog_url.rsplit("/", 1)[-1].removesuffix(".tif"))
        return {"value": RAW[key] * scale}

    namespace["_sample_cog_sync"] = fake_cog
    return namespace


def test_extract_pulls_only_the_named_functions_verbatim():
    source = FIXTURE.read_text()
    code = oc.extract(source, NAMES)
    assert code.startswith("def _sample_cog_sync(") and "def _sample_reflectance_at_point(" in code
    assert "scaled = raw * 0.0001 if raw > 100 else raw" in code  # their conversion, untouched
    assert "logger = " not in code  # module-level code is left out
    with pytest.raises(ValueError, match="not found"):
        oc.extract(source, ["_no_such_function"])


def test_their_formula_differs_from_the_esa_rule_by_the_offset_on_a_baseline_05_scene():
    ns = _their_functions()
    scene = oc.run_scene(
        ns["_sample_reflectance_at_point"], _feature("S2C_NEW", "05.13", "2026-10-16"), _target()
    )
    assert scene["offset_dn"] == -1000
    lake = scene["points"]["Rawal Lake (water)"]
    assert lake["bands"]["B08"] == {
        "raw": 1131.0,
        "theirs": 0.1131,
        "ours": 0.0131,
        "difference": 0.1,
    }
    # Their deep water reads brighter in near-infrared than the dark-water limit; the ESA value is under it.
    assert lake["nir_theirs"] > oc.DARK_WATER_NIR_MAX > lake["nir_ours"]
    forest = scene["points"]["Margalla Hills (forest)"]
    assert forest["ndvi_theirs"] == pytest.approx((0.44 - 0.16) / (0.44 + 0.16), abs=1e-6)
    assert forest["ndvi_ours"] == pytest.approx((0.34 - 0.06) / (0.34 + 0.06), abs=1e-6)
    assert oc.verdict(scene)


def test_no_difference_on_a_scene_before_the_offset():
    ns = _their_functions(scale=0.25)  # the same points as 03.00 DN, without the +1000
    scene = oc.run_scene(
        ns["_sample_reflectance_at_point"], _feature("S2B_OLD", "03.00", "2021-11-06"), _target()
    )
    assert scene["offset_dn"] == 0
    for point in scene["points"].values():
        for row in point["bands"].values():
            assert row["difference"] == 0
    assert not oc.verdict(scene)


def _report(head_hash: str | None = "same") -> tuple[dict[str, Any], oc.Target]:
    ns = _their_functions()
    target = _target()
    sample = ns["_sample_reflectance_at_point"]
    old = oc.run_scene(sample, _feature("S2B_OLD", "03.00", "2021-11-06"), target)
    new = oc.run_scene(sample, _feature("S2C_NEW", "05.13", "2026-10-16"), target)
    code_hash = oc.function_hash(oc.extract(FIXTURE.read_text(), NAMES))
    head = code_hash if head_hash == "same" else head_hash
    return oc.build_report(target, code_hash, head, [old, new]), target


def test_the_report_names_the_scene_the_defect_shows_on_and_whether_it_is_still_at_head():
    report, _ = _report()
    assert report["defect"] and report["defect_on"] == ["S2C_NEW"]
    assert report["still_at_head"] is True
    report, _ = _report(head_hash="other")
    assert report["still_at_head"] is False
    report, _ = _report(head_hash=None)
    assert report["still_at_head"] is None


def test_issue_body_and_draft_quote_the_numbers_the_commit_and_the_decision_path():
    report, target = _report()
    body = oc.issue_body(report, target, job_url="https://gitlab.example/-/jobs/1")
    assert "commit `cadb0b0`" in body and "still on the default branch" in body
    assert "| Rawal Lake (water) | B08 | 1131 | 0.1131 | 0.0131 | 0.1000 |" in body
    assert "defect is **present** (1 of 2 scenes" in body
    assert "/artifacts/reports/outside-check/report.json" in body
    assert f"<!-- fingerprint:{report['fingerprint']} -->" in body
    draft = oc.draft_upstream(report, target)
    assert "`_sample_reflectance_at_point`" in draft and "BOA_ADD_OFFSET = -1000" in draft
    assert "near-infrared reflectance 0.113" in draft and "offset is 0.013" in draft
    assert "Key it on the item's baseline, not the date" in draft
    # The draft is quoted in the issue, and the issue says nothing leaves GitLab.
    assert "> Suggested fix:" in body and "Nothing is sent outside GitLab" in body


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
    known = oc.load_known_outside(path)
    assert oc.known_decision(report, known)["upstream"] == "https://x/1"
    decisions["outside"][key]["function_hash"] = "changed"
    path.write_text(json.dumps(decisions))
    assert oc.known_decision(report, oc.load_known_outside(path)) is None
    assert oc.load_known_outside(tmp_path / "missing.json") == {}


def test_the_registry_pins_planetary_explorer_at_a_commit():
    [target] = oc.load_registry()
    assert target.repo == "microsoft/Planetary-Explorer" and target.ref.startswith("cadb0b0")
    assert target.entry in target.functions and target.old_item.startswith("S2B_MSIL2A_2021")
    assert {p["label"] for p in target.points} >= {"Rawal Lake (water)"}
