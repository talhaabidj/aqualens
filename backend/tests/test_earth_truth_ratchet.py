"""Known-violations ratchet of the Earth Truth check (pure logic, no scenes needed)."""

from __future__ import annotations

import json

from app.science import earth_truth as et


def test_classify_splits_new_known_and_resolved():
    r = et.Ratchet.classify(failing={"a/x", "b/x"}, known={"b/x", "c/x"})
    assert r.new == ("a/x",) and r.known == ("b/x",) and r.resolved == ("c/x",)


def test_exit_codes():
    clean = et.Ratchet((), (), ())
    known_only = et.Ratchet((), ("b/x",), ())
    shrinkable = et.Ratchet((), (), ("c/x",))
    new = et.Ratchet(("a/x",), ("b/x",), ())
    assert et.exit_code(clean, regressions=0) == et.EXIT_PASS
    assert et.exit_code(known_only, regressions=0) == et.EXIT_KNOWN_ONLY
    assert et.exit_code(shrinkable, regressions=0) == et.EXIT_KNOWN_ONLY
    assert et.exit_code(new, regressions=0) == et.EXIT_FAIL
    assert et.exit_code(clean, regressions=1) == et.EXIT_MOVED
    assert et.exit_code(known_only, regressions=1) == et.EXIT_MOVED
    assert et.exit_code(new, regressions=1) == et.EXIT_FAIL


def test_repository_known_list_matches_current_science(tmp_path):
    """The committed list covers exactly today's failures: no new, none stale."""
    results, pair_checks = et.run()
    known = et.load_known_violations()
    report = et.write_reports(results, pair_checks, tmp_path, known)
    summary = report["summary"]
    assert summary["new_violations"] == []
    assert summary["resolved_known_violations"] == []
    junit = (tmp_path / "junit.xml").read_text()
    assert 'failures="0"' in junit and f'skipped="{len(known)}"' in junit
    assert json.loads((tmp_path / "report.json").read_text())["summary"]["status"] in {
        "known",
        "pass",
    }
