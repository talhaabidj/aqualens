"""Tests for ci/llm_energy_crosscheck.py with a stub estimator (EcoLogits is not needed in CI)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_energy_crosscheck as lc

ROOT = Path(__file__).resolve().parents[1]


def stub(call):
    return 0.01 * call["tokens_out"] / 100, 0.05 * call["tokens_out"] / 100


def test_both_methods_are_reported_per_model_and_per_assessment():
    doc = {
        "assessments": [
            {"assessment": 1, "calls": [{"model": "m", "tokens_out": 100, "latency_s": 1.0}] * 2},
            {"assessment": 2, "calls": [{"model": "m", "tokens_out": 200, "latency_s": 1.0}] * 4},
        ]
    }
    text = lc.summarise(doc, estimate=stub)
    assert "| m | 6 | 0.020–0.100 Wh | 0.24 Wh (0.06–1.0) |" in text
    # per assessment: medians of (0.02, 0.08) low and (0.10, 0.40) high; Google 3 calls x 0.24
    assert "EcoLogits 0.05–0.25 Wh, Google's median 0.72 Wh (0.18–3.00)" in text


def test_the_committed_call_record_is_well_formed():
    doc = json.loads((ROOT / "docs/green-data/llm-calls-2026-10.json").read_text())
    calls = [c for a in doc["assessments"] for c in a["calls"]]
    assert len(doc["assessments"]) == 25 and len(calls) == 80
    assert all(c["tokens_out"] > 0 and c["model"].startswith("gemini") for c in calls)
