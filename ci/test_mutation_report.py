"""Tests for ci/mutation_report.py: the tallies, the floors and the summary."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutation_report as mr

RESULTS = """
    duo_policy.x_check__mutmut_1: killed
    duo_policy.x_check__mutmut_2: survived
    duo_policy.x_check__mutmut_3: killed
    duo_policy.x_check__mutmut_4: killed
    goahead_guard.x_check__mutmut_1: killed
    goahead_guard.x_check__mutmut_2: timeout
    goahead_guard.x_main__mutmut_3: survived
    agent_notes.x_clean__mutmut_1: killed
    agent_notes.xǁSourcesǁjob__mutmut_2: killed
    main_health.x_run__mutmut_1: killed
    main_health.x_run__mutmut_2: killed
    main_health.x_run__mutmut_3: survived
    main_health.x_run__mutmut_4: no tests
not a mutant line
"""


def test_parse_counts_by_module_and_status():
    counts = mr.parse(RESULTS)
    assert counts["duo_policy"] == {"killed": 3, "survived": 1}
    assert counts["goahead_guard"] == {"killed": 1, "timeout": 1, "survived": 1}
    assert mr.survivors(RESULTS)["main_health"] == ["x_run__mutmut_3"]


TEST_FLOORS = {"duo_policy": 0.60, "goahead_guard": 0.70, "agent_notes": 0.60, "main_health": 0.50}


def test_judge_applies_the_floors(monkeypatch):
    monkeypatch.setattr(mr, "FLOORS", dict(TEST_FLOORS))
    rows, problems = mr.judge(mr.parse(RESULTS))
    by = {r["module"]: r for r in rows}
    assert by["duo_policy"]["killed_share"] == 0.75 and by["duo_policy"]["timeout"] == 0
    assert by["main_health"]["other"] == 1 and by["main_health"]["total"] == 4
    # goahead_guard: 1 of 3 killed (33 %) is under its 70 % floor.
    assert any(p.startswith("goahead_guard: 1 of 3 killed (33 %)") for p in problems)
    monkeypatch.setitem(mr.FLOORS, "goahead_guard", 0.3)
    _, problems = mr.judge(mr.parse(RESULTS))
    assert problems == []
    _, problems = mr.judge({"duo_policy": {"killed": 1}})
    assert "goahead_guard: no mutants were run" in problems


def test_main_writes_the_report_and_fails_under_a_floor(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, "FLOORS", dict(TEST_FLOORS))
    results = tmp_path / "results.txt"
    results.write_text(RESULTS)
    assert mr.main([str(results), str(tmp_path / "out")]) == 1
    text = (tmp_path / "out" / "summary.md").read_text()
    assert "**8 of 13 mutants killed**" in text
    assert "| `main_health` | 4 | 2 | 1 | 0 | 1 | 50 % | 50 % |" in text
    assert "| `duo_policy` | 4 | 3 | 1 | 0 | 0 | 75 % | 60 % |" in text
    assert "goahead_guard: 1 of 3 killed (33 %) is under the floor of 70 %" in text
    assert "`main_health` (1): `x_run__mutmut_3`" in text
    metrics = (tmp_path / "out" / "metrics.txt").read_text()
    assert "mutation_agent_notes_killed 2\nmutation_agent_notes_total 2\n" in metrics
    assert mr.main([]) == 2


def test_the_floors_sit_under_the_measured_shares():
    measured = {  # the first CI run, job 17445956851
        "duo_policy": 590 / 715,
        "goahead_guard": 338 / 441,
        "agent_notes": 523 / 926,
        "main_health": 324 / 530,
    }
    for module, share in measured.items():
        assert share - 0.06 < mr.FLOORS[module] < share
