"""What Earth Truth reports when something is wrong: each moved output named, new and known
violations told apart in JUnit and the MR summary, missing files handled, NaN written as null.
Synthetic scenes only; the real golden set is checked in test_science_cli."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from app.science import earth_truth as et
from app.science import golden
from app.science import invariants as inv
from tests.test_science_foundation import _site, _synthetic_cut

FAILING = inv.InvariantResult("dark_water_nir_p10", False, 0.21, 0.05, "NIR too bright")


def _result() -> et.SiteResult:
    return et.evaluate_site(_site(), _synthetic_cut())


def _approved(res: et.SiteResult) -> dict:
    out = res.outputs()
    return {k: out[k] for k in ("indices", "water_fraction", "score", "level", "confidence")}


def test_compare_names_every_output_that_moved():
    res = _result()
    approved = _approved(res)
    first = next(iter(approved["indices"]))
    moved = {
        **approved,
        "indices": {**approved["indices"], first: approved["indices"][first] + 0.5},
        "water_fraction": approved["water_fraction"] + 0.5,
        "level": "high" if approved["level"] != "high" else "low",
        "confidence": "insufficient",
    }
    messages = et.compare(res, moved, et.DEFAULT_TOLERANCE)
    assert {m.split(":")[0] for m in messages} == {first, "water_fraction", "level", "confidence"}


def test_compare_treats_a_value_that_appeared_or_vanished_as_moved():
    res = _result()
    approved = _approved(res)
    name = next(iter(approved["indices"]))
    assert et.compare(
        res, {**approved, "indices": {**approved["indices"], name: None}}, et.DEFAULT_TOLERANCE
    )
    assert et._close(None, None, 0.0) and not et._close(None, 0.0, 1.0)


def test_an_older_expectation_without_confidence_is_not_a_regression():
    res = _result()
    approved = _approved(res)
    del approved["confidence"]
    assert et.compare(res, approved, et.DEFAULT_TOLERANCE) == []


def test_a_site_passes_only_with_every_invariant_and_no_regression():
    res = _result()
    assert res.passed
    res.regressions = ["score: 10 → 20"]
    assert not res.passed
    res.regressions, res.invariants = [], [*res.invariants, FAILING]
    assert not res.passed


def test_a_new_violation_fails_and_a_known_one_is_skipped(tmp_path):
    res = _result()
    res.invariants = [*res.invariants, FAILING]
    results = {"synthetic": res}
    key = et.violation_key("synthetic", FAILING.name)

    new = et.write_reports(results, [], tmp_path / "new")
    assert new["summary"]["status"] == "fail" and new["summary"]["new_violations"] == [key]
    junit = (tmp_path / "new" / "junit.xml").read_text()
    assert 'failures="1"' in junit and "NIR too bright" in junit
    assert "❌ dark_water_nir_p10" in (tmp_path / "new" / "summary.md").read_text()

    known = {key: {"reason": "offset", "tracking": "#4"}}
    tracked = et.write_reports(results, [], tmp_path / "known", known)
    assert tracked["summary"]["status"] == "known"
    junit = (tmp_path / "known" / "junit.xml").read_text()
    assert 'failures="0"' in junit and 'skipped="1"' in junit and "known violation (#4)" in junit
    assert "🟠 dark_water_nir_p10" in (tmp_path / "known" / "summary.md").read_text()


def test_a_known_violation_that_now_passes_is_listed_for_removal(tmp_path):
    report = et.write_reports({"synthetic": _result()}, [], tmp_path, {"synthetic/gone": {}})
    assert report["summary"]["resolved_known_violations"] == ["synthetic/gone"]
    assert "remove from `truth/known_violations.json`" in (tmp_path / "summary.md").read_text()


def test_moved_values_and_a_failed_cross_baseline_pair_are_reported(tmp_path):
    res = _result()
    res.regressions = ["score: 10 → 20"]
    pair = inv.InvariantResult("cross_baseline_nir", False, 0.08, 0.02, "baselines disagree")
    report = et.write_reports({"synthetic": res}, [pair], tmp_path)
    assert report["summary"]["status"] == "fail"  # the failed pair is a new violation
    assert report["summary"]["new_violations"] == ["cross_baseline/cross_baseline_nir"]
    junit = (tmp_path / "junit.xml").read_text()
    assert 'failures="2"' in junit and "score: 10 → 20" in junit
    summary = (tmp_path / "summary.md").read_text()
    assert "Cross-baseline check `cross_baseline_nir`: ❌" in summary and "⚠️ score" in summary

    only_moved = et.build_report({"synthetic": res}, [])
    assert only_moved["summary"]["status"] == "moved"


def test_report_json_writes_nan_as_null_and_numpy_scalars_as_numbers(tmp_path):
    res = _result()
    res.water_p10_nir = float("nan")
    et.write_reports({"synthetic": res}, [], tmp_path)
    assert (
        json.loads((tmp_path / "report.json").read_text())["sites"]["synthetic"]["water_p10_nir"]
        is None
    )
    assert "| — |" in (tmp_path / "summary.md").read_text()
    assert et._json_default(float("nan")) is None
    assert et._json_default(np.float32(0.5)) == 0.5 and et._json_default(np.int64(3)) == 3
    with pytest.raises(TypeError):
        et._json_default(object())


def test_missing_truth_files_mean_no_expectations_and_no_known_violations(tmp_path):
    missing = tmp_path / "absent.json"
    assert et.load_expectations(missing) == {"tolerance": et.DEFAULT_TOLERANCE, "sites": {}}
    assert et.load_known_violations(missing) == {}
    assert golden.load_lock(missing) == {}


def test_run_skips_sites_whose_scene_was_never_fetched(tmp_path):
    results, pairs = et.run(tmp_path)
    assert results == {} and pairs == []


def test_duplicate_site_ids_are_refused(tmp_path):
    entry = '[[site]]\nid = "a"\nname = "A"\nlon = 1\nlat = 2\nwindow = ""\nkind = "water"\n'
    sites = tmp_path / "sites.toml"
    sites.write_text(entry + "\n" + entry)
    with pytest.raises(ValueError, match="duplicate"):
        golden.load_sites(sites)


def test_golden_verify_reports_a_tampered_scene(tmp_path, capsys, monkeypatch):
    _synthetic_cut().save(tmp_path / "s")
    sidecar = tmp_path / "s.json"
    sidecar.write_text(json.dumps({**json.loads(sidecar.read_text()), "sha256": "0" * 64}))
    problems = golden.verify(tmp_path)
    assert len(problems) == 1 and problems[0].startswith("s: ")

    monkeypatch.setattr(golden, "verify", lambda: problems)
    assert golden.main(["verify"]) == 1
    captured = capsys.readouterr()
    assert "1 problem(s)" in captured.out and "✗ s:" in captured.err


def test_golden_pin_and_fetch_act_only_on_the_named_sites(monkeypatch):
    seen: dict[str, list[str]] = {}
    monkeypatch.setattr(golden, "_pin", lambda sites: seen.update(pin=[s.id for s in sites]))
    monkeypatch.setattr(golden, "_fetch", lambda sites: seen.update(fetch=[s.id for s in sites]))
    site = golden.load_sites()[0].id
    assert golden.main(["pin", "--site", site]) == 0
    assert golden.main(["fetch", "--site", site]) == 0
    assert seen == {"pin": [site], "fetch": [site]}


def test_site_results_keep_nan_out_of_their_outputs():
    res = _result()
    res.score = float("nan")
    assert not any(isinstance(v, float) and math.isnan(v) for v in res.outputs().values())
