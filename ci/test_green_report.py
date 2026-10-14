"""Tests for ci/green_report.py using the exact line formats Eco CI v5.3.0 writes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import green_report as gr  # noqa: E402

METRICS = """\
"backend: Label: backend (ruff + black + pytest): Energy Used [Joules]:" 215.102
"backend: Label: backend (ruff + black + pytest): Duration [seconds]:" 78.31
"backend: Energy [Joules]:" 215.10
"backend: Avg. CPU Utilization:" 61.2
"backend: Avg. Power [Watts]:" 2.75
"backend: Duration [seconds]:" 78.31
"backend: Overhead from Eco CI - Energy [Joules]:" 0.33
"""
OUTPUT = """\
CO₂ from energy is: 0.034596 g
CO₂ from manufacturing (embodied carbon) is: 0.011400 g
<a href='x'>Carbon Intensity</a> for this location: <b>579 gCO₂eq/kWh</b>
"""


def test_parse_metrics_ignores_label_and_overhead_lines():
    m = gr.parse_metrics(METRICS)
    assert m["Energy [Joules]"] == pytest.approx(215.10)
    assert m["Duration [seconds]"] == pytest.approx(78.31)
    assert not any("Overhead" in k or "Label" in k for k in m)


def test_parse_output_reads_operational_embodied_and_intensity():
    assert gr.parse_output(OUTPUT) == (pytest.approx(0.034596), pytest.approx(0.0114), 579.0)


def test_sci_is_operational_plus_embodied_per_pipeline(tmp_path):
    eco = tmp_path / "eco"
    eco.mkdir()
    for job in ("backend", "frontend"):
        (eco / f"{job}.metrics.txt").write_text(METRICS.replace("backend", job))
        (eco / f"{job}.output.txt").write_text(OUTPUT)
    summary = gr.summarise(gr.collect(eco))
    assert summary["energy_joules"] == pytest.approx(430.2)
    assert summary["sci_g_per_pipeline"] == pytest.approx(2 * (0.034596 + 0.0114), rel=1e-6)
    gr.write(summary, tmp_path / "out")
    metrics = (tmp_path / "out" / "metrics.txt").read_text()
    assert metrics.startswith("pipeline_energy_joules 430.2")
    assert (
        json.loads((tmp_path / "out" / "report.json").read_text())["functional_unit"]
        == "one pipeline run"
    )


def test_missing_measurements_exit_nonzero(tmp_path):
    assert gr.main(["--eco-dir", str(tmp_path), "--out", str(tmp_path / "o")]) == 1


def test_allow_empty_accepts_a_pipeline_that_measured_nothing(tmp_path):
    args = ["--eco-dir", str(tmp_path), "--out", str(tmp_path / "o"), "--allow-empty"]
    assert gr.main(args) == 0
