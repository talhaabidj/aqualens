"""Tests for ci/lighthouse_check.py: the budgets, the summary and the metrics report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lighthouse_check as lc


def report(folder: Path, page: str, lcp: float, cls: float, perf: float = 0.97) -> None:
    lhr = {
        "audits": {
            "largest-contentful-paint": {"numericValue": lcp},
            "cumulative-layout-shift": {"numericValue": cls},
            "total-blocking-time": {"numericValue": 40.0},
        },
        "categories": {
            "performance": {"score": perf},
            "accessibility": {"score": 1.0},
            "best-practices": {"score": None},
        },
    }
    (folder / f"{page}.json").write_text(json.dumps(lhr))


def test_pages_within_budget_pass_and_are_reported(tmp_path):
    report(tmp_path, "landing", 900.0, 0.01)
    report(tmp_path, "verified", 2500.0, 0.1)  # the limits themselves are within budget
    assert lc.main([str(tmp_path)]) == 0
    text = (tmp_path / "summary.md").read_text()
    assert "| landing | 0.90 s | 0.010 | 40 ms | 97 | 100 | None |" in text
    assert "Every page within budget" in text
    assert "lighthouse_verified_lcp_ms 2500\n" in (tmp_path / "metrics.txt").read_text()


def test_a_slow_or_shifting_page_breaks_the_budget(tmp_path):
    report(tmp_path, "dashboard", 2600.0, 0.02)
    report(tmp_path, "assessment", 1200.0, 0.25)
    assert lc.main([str(tmp_path)]) == 1
    text = (tmp_path / "summary.md").read_text()
    assert "dashboard: LCP 2.60 s > 2.5 s" in text and "assessment: CLS 0.250 > 0.1" in text


def test_no_reports_is_not_a_failure(tmp_path):
    assert lc.main([str(tmp_path)]) == 0
