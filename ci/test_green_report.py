"""Tests for ci/green_report.py using the exact line formats Eco CI v5.3.0 writes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import green_report as gr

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


def _eco(tmp_path, jobs):
    eco = tmp_path / "eco"
    eco.mkdir()
    for job in jobs:
        (eco / f"{job}.metrics.txt").write_text(METRICS.replace("backend", job))
        (eco / f"{job}.output.txt").write_text(OUTPUT)
    return eco


def _previous(tmp_path, joules):
    prev = tmp_path / "previous.json"
    prev.write_text(json.dumps({"jobs": [{"job": j, "joules": v} for j, v in joules.items()]}))
    return prev


def test_a_job_that_grew_past_the_threshold_raises_the_warning_exit(tmp_path):
    eco = _eco(tmp_path, ["backend", "frontend"])  # each measures 215.1 J
    prev = _previous(tmp_path, {"backend": 150.0, "frontend": 210.0, "gone": 99.0})
    out = tmp_path / "out"
    code = gr.main(["--eco-dir", str(eco), "--out", str(out), "--previous", str(prev)])
    assert code == gr.EXIT_REGRESSED  # backend +43 %
    report = json.loads((out / "report.json").read_text())
    rows = {r["job"]: r for r in report["comparison"]}
    assert rows["backend"]["regressed"] and not rows["frontend"]["regressed"]
    assert "gone" not in rows  # a job that no longer runs is not compared
    assert "⚠️ grew" in (out / "summary.md").read_text()


def test_small_jobs_and_a_missing_previous_report_never_alarm(tmp_path):
    eco = _eco(tmp_path, ["backend"])
    prev = _previous(tmp_path, {"backend": 10.0})  # under 20 J: noise
    args = ["--eco-dir", str(eco), "--out", str(tmp_path / "o"), "--previous", str(prev)]
    assert gr.main(args) == 0
    assert gr.compare(gr.summarise(gr.collect(eco)), None, 30.0) == []


def test_runner_noise_on_a_short_job_is_not_an_alarm(tmp_path):
    # Main pipeline 2962771388 against its predecessor: earth-truth 56.3 -> 79.0 J, +40 % but 23 J.
    summary = {"jobs": [{"job": "earth-truth", "joules": 79.0}]}
    previous = {"jobs": [{"job": "earth-truth", "joules": 56.3}]}
    row = gr.compare(summary, previous, 30.0)[0]
    assert row["change_pct"] > 30 and not row["regressed"]
    previous = {"jobs": [{"job": "earth-truth", "joules": 40.0}]}  # +39 J: an alarm
    assert gr.compare(summary, previous, 30.0)[0]["regressed"]


def test_every_other_finished_job_is_modelled_from_the_measured_power(tmp_path):
    eco = _eco(tmp_path, ["backend", "frontend"])  # each measures 215.1 J
    summary = gr.summarise(gr.collect(eco))
    listed = [
        {"name": "backend", "status": "success", "duration": 999},  # measured: not modelled
        {"name": "semgrep-sast", "status": "success", "duration": 40.0},
        {"name": "pip-audit", "status": "failed", "duration": 20.0},
        {"name": "dependency-scanning", "status": "running", "duration": None},
        {"name": "green-report", "status": "running", "duration": None},
        {"name": "deploy-production", "status": "manual", "duration": None},
    ]
    full = gr.full_boundary(summary, listed)
    watts = summary["jobs"][0]["joules"] / summary["jobs"][0]["seconds"]
    assert full["modelled_watts"] == round(watts, 3)
    assert [r["job"] for r in full["modelled_jobs"]] == ["semgrep-sast", "pip-audit"]
    assert full["modelled_jobs"][0]["joules"] == round(40.0 * watts, 1)
    assert full["not_counted"] == ["dependency-scanning", "green-report"]
    assert full["sci_g_full"] > summary["sci_g_per_pipeline"]
    out = tmp_path / "out"
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(json.dumps(listed))
    args = ["--eco-dir", str(eco), "--out", str(out), "--pipeline-jobs", str(jobs_file)]
    assert gr.main(args) == 0
    assert "pipeline_sci_full_gco2e" in (out / "metrics.txt").read_text()
    assert "every job" in (out / "summary.md").read_text()
    nothing = {"jobs": [], "sci_g_per_pipeline": 0, "energy_joules": 0}
    assert gr.full_boundary(nothing, listed)["power_source"] == "the runner coefficient"


def test_a_pipeline_that_measured_nothing_still_reports_every_job(tmp_path):
    # A documentation-only merge runs none of the Eco CI jobs: the other jobs are still counted.
    empty = tmp_path / "eco"
    empty.mkdir()
    listed = [{"name": "semgrep-sast", "status": "success", "duration": 40.0}]
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(json.dumps(listed))
    previous = {
        "jobs": [{"job": "backend", "seconds": 100.0, "joules": 300.0, "co2_embodied_g": 0.01}]
    }
    prev_file = tmp_path / "prev.json"
    prev_file.write_text(json.dumps(previous))
    out = tmp_path / "out"
    args = ["--eco-dir", str(empty), "--out", str(out), "--pipeline-jobs", str(jobs_file)]
    assert gr.main([*args, "--previous", str(prev_file)]) == 0
    report = json.loads((out / "report.json").read_text())
    assert report["sci_g_per_pipeline"] == 0 and report["sci_g_full"] > 0
    summary_md = (out / "summary.md").read_text()
    assert "No job of this pipeline was measured by Eco CI" in summary_md
    assert "SCI per pipeline run: 0 " not in summary_md
    assert (
        report["modelled_watts"] == 3.0 and report["power_source"] == "the last measured pipeline"
    )
    assert report["baseline_jobs"] == previous["jobs"]  # carried forward
    later = gr.compare({"jobs": [{"job": "backend", "joules": 310.0}]}, report, 30.0)
    assert later and later[0]["previous_joules"] == 300.0  # the next pipeline keeps its baseline
    assert gr.main(args) == 0  # no earlier report: the runner coefficient
    assert json.loads((out / "report.json").read_text())["power_source"] == "the runner coefficient"
    assert gr.main(["--eco-dir", str(empty), "--out", str(out), "--allow-empty"]) == 0


def test_fetching_outside_ci_gives_no_previous_report(monkeypatch):
    monkeypatch.delenv("CI_API_V4_URL", raising=False)
    assert gr.fetch_previous() is None


def test_the_pipeline_is_also_written_as_an_impact_framework_manifest(tmp_path, monkeypatch):
    """Impact Framework recomputes SCI = (E * I + M) from these inputs with its own builtins."""
    monkeypatch.setenv("CI_PIPELINE_CREATED_AT", "2026-10-17T06:40:00Z")
    summary = {
        "jobs": [
            {"job": "backend", "seconds": 161.4, "joules": 432.01, "co2_operational_g": 0.0694817,
             "co2_embodied_g": 0.0234588, "grid_g_per_kwh": 579.0, "co2_total_g": 0.0929405},
            {"job": "e2e", "seconds": 0.2, "joules": 1.0, "co2_operational_g": 0.0001,
             "co2_embodied_g": 0.0, "grid_g_per_kwh": None, "co2_total_g": 0.0001},
        ],
        "energy_joules": 433.01, "energy_wh": 0.12, "co2_operational_g": 0.0695,
        "co2_embodied_g": 0.0235, "sci_g_per_pipeline": 0.093, "method": "m",
    }  # fmt: skip
    gr.write(summary, tmp_path)
    manifest = json.loads((tmp_path / "impact.yml").read_text())
    backend = manifest["tree"]["children"]["backend"]
    assert backend["pipeline"]["compute"] == [
        "energy-kwh",
        "operational-carbon",
        "total-carbon",
        "sci",
    ]
    [obs] = backend["inputs"]
    assert obs == {"timestamp": "2026-10-17T06:40:00Z", "duration": 161, "energy-joules": 432.01,
                   "grid/carbon-intensity": 579.0, "carbon-embodied": 0.0234588, "pipelines": 1}  # fmt: skip
    e2e = manifest["tree"]["children"]["e2e"]["inputs"][0]
    assert e2e["duration"] == 1 and e2e["grid/carbon-intensity"] == gr.GRID_G_PER_KWH
    plugins = manifest["initialize"]["plugins"]
    assert plugins["energy-kwh"]["config"]["denominator"] == 3600000  # J -> kWh
    assert manifest["aggregation"] == {"metrics": ["carbon", "sci"], "type": "both"}
    # E * I + M for backend, as Impact Framework computes it
    assert 432.01 / 3.6e6 * 579 + 0.0234588 == pytest.approx(0.0929405, rel=1e-5)


def test_nothing_measured_writes_no_manifest(tmp_path):
    gr.write({"jobs": [], "energy_joules": 0, "energy_wh": 0, "sci_g_per_pipeline": 0, "method": "m"},
             tmp_path)  # fmt: skip
    assert not (tmp_path / "impact.yml").exists()


def test_the_baseline_is_the_median_of_recent_runs_not_one_low_reading():
    # 21 October: Earth Truth read 62.6 J once among runs near 80 J; the next ordinary 87.8 J run
    # was an alarm against that one reading.
    previous = {"history": {"earth-truth": [81.5, 98.7, 95.7, 90.3, 95.9, 82.0, 71.4, 62.6]}}
    row = gr.compare({"jobs": [{"job": "earth-truth", "joules": 87.8}]}, previous, 30.0)[0]
    assert row["previous_joules"] == pytest.approx(86.15) and not row["regressed"]
    # Real growth against the same history still raises it.
    assert gr.compare({"jobs": [{"job": "earth-truth", "joules": 140.0}]}, previous, 30.0)[0][
        "regressed"
    ]


def test_each_report_carries_the_last_runs_forward(tmp_path):
    eco = _eco(tmp_path, ["backend"])  # measures 215.1 J
    prev = tmp_path / "previous.json"
    prev.write_text(json.dumps({"history": {"backend": [200.0] * 10, "e2e": [800.0]}}))
    out = tmp_path / "out"
    gr.main(["--eco-dir", str(eco), "--out", str(out), "--previous", str(prev)])
    history = json.loads((out / "report.json").read_text())["history"]
    assert history["backend"] == [200.0] * 9 + [215.1]  # the oldest run drops out
    assert history["e2e"] == [800.0]  # a job not measured this time keeps its runs


def test_a_report_from_before_the_history_counts_as_one_run():
    assert gr.history_of({"jobs": [{"job": "backend", "joules": 150.0}]}) == {"backend": [150.0]}
    assert gr.history_of({"baseline_jobs": [{"job": "e2e", "joules": 700.0}]}) == {"e2e": [700.0]}
    assert gr.history_of(None) == {}
