"""Aggregate Eco CI measurements of one pipeline into an SCI report.

Every CI job is wrapped with Eco CI, which estimates the job's CPU energy from measured CPU utilisation
and a SPECpower curve for the GitLab hosted runner, and writes ``metrics.txt`` (GitLab metrics format)
and ``eco-ci-output.txt`` (incl. operational and embodied CO2e). Each job copies both into
``eco/<job>.metrics.txt`` / ``eco/<job>.output.txt``; this script reads them all and reports:

- per job: duration, energy (J), operational CO2e, embodied CO2e
- per pipeline (functional unit R = one pipeline run):  SCI = (E·I + M) / R

Outputs ``reports/green/report.json``, ``summary.md`` and ``metrics.txt`` (GitLab metrics report, so
merge requests show the change against the target branch in the widget).

Regression alarm: with ``--fetch-previous`` (CI) or ``--previous FILE``, each job's energy is compared
with the median of the same job over the last ``HISTORY`` reports on the default branch (each report
carries that history forward), not with one earlier run: on 21 October a single low Earth Truth
reading (62.6 J, where the last 25 main runs read 62 to 99 J, median about 80 J) made the next
ordinary run (87.8 J) an alarm. A job that grew by more than
``--warn-pct`` (default 30 %) and by more than ``MIN_DELTA_J`` makes the script exit 3, which CI shows
as a warning: Eco CI estimates move with runner load, so the alarm asks a person to look rather than
blocking a merge. Jobs under 20 J are not compared (their energy is mostly noise), and growth under
``MIN_DELTA_J`` is not an alarm: replayed over 220 reports from 13 to 19 October, all 14 alarms it
removes were the short Earth Truth job moving by 11 to 23 J, and the 51 it keeps are real growth
(e2e from about 105 J to 780–870 J as the keyboard, Lighthouse and accessibility suites were added).
Without a previous report there is no comparison and no alarm.

Full boundary: with ``--full-boundary`` (CI), every other job of the pipeline that has finished is
counted too. Those jobs are not wrapped by Eco CI, so their energy is **modelled**: the job's run time
× the median power (W) and embodied rate (g/s) that Eco CI measured on this pipeline's own jobs, on
the same runner type. The report keeps the measured total (``sci_g_per_pipeline``) and adds the full
total (``sci_g_full``), labelled as such. Jobs that finish after the report (this job, the Impact
Framework recompute, a scan still running) are listed as not counted.

Usage: python ci/green_report.py [--eco-dir eco] [--out reports/green] [--fetch-previous]
       [--full-boundary]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_METRIC = re.compile(r'^"(?P<job>[^:]+): (?P<name>[^"]+):"\s+(?P<value>[-0-9.eE]+)\s*$')
_CO2_ENERGY = re.compile(r"CO₂ from energy is:\s*([0-9.eE-]+)\s*g")
_CO2_EMBODIED = re.compile(r"CO₂ from manufacturing \(embodied carbon\) is:\s*([0-9.eE-]+)\s*g")
_INTENSITY = re.compile(r"for this location:\s*(?:<b>)?([0-9.]+)\s*gCO₂eq/kWh")

EXIT_REGRESSED = 3
MIN_COMPARABLE_J = 20.0
MIN_DELTA_J = 25.0  # growth smaller than this is runner noise on a short job, never an alarm
HISTORY = 10  # the baseline is the median of a job's last this-many measured runs


@dataclass(frozen=True, slots=True)
class JobEnergy:
    job: str
    seconds: float
    joules: float
    co2_operational_g: float
    co2_embodied_g: float
    grid_g_per_kwh: float | None

    @property
    def co2_total_g(self) -> float:
        return self.co2_operational_g + self.co2_embodied_g


def parse_metrics(text: str) -> dict[str, float]:
    """Job-level totals from an Eco CI metrics.txt (ignores the per-label duplicates)."""
    out: dict[str, float] = {}
    for line in text.splitlines():
        m = _METRIC.match(line.strip())
        if m and "Label:" not in m.group("name") and "Overhead" not in m.group("name"):
            out[m.group("name")] = float(m.group("value"))
    return out


def parse_output(text: str) -> tuple[float, float, float | None]:
    """(operational g, embodied g, grid intensity) from eco-ci-output.txt; last block wins."""
    op = _CO2_ENERGY.findall(text)
    em = _CO2_EMBODIED.findall(text)
    gi = _INTENSITY.findall(text)
    return (
        float(op[-1]) if op else 0.0,
        float(em[-1]) if em else 0.0,
        float(gi[-1]) if gi else None,
    )


def collect(eco_dir: Path) -> list[JobEnergy]:
    jobs = []
    for metrics_file in sorted(eco_dir.glob("*.metrics.txt")):
        job = metrics_file.name.removesuffix(".metrics.txt")
        m = parse_metrics(metrics_file.read_text(encoding="utf-8", errors="replace"))
        output = metrics_file.with_name(f"{job}.output.txt")
        op, em, gi = (
            parse_output(output.read_text(encoding="utf-8", errors="replace"))
            if output.exists()
            else (0.0, 0.0, None)
        )
        jobs.append(
            JobEnergy(
                job=job,
                seconds=m.get("Duration [seconds]", 0.0),
                joules=m.get("Energy [Joules]", 0.0),
                co2_operational_g=op,
                co2_embodied_g=em,
                grid_g_per_kwh=gi,
            )
        )
    return jobs


def summarise(jobs: list[JobEnergy]) -> dict[str, object]:
    total_j = sum(j.joules for j in jobs)
    total_op = sum(j.co2_operational_g for j in jobs)
    total_em = sum(j.co2_embodied_g for j in jobs)
    return {
        "functional_unit": "one pipeline run",
        "jobs": [asdict(j) | {"co2_total_g": j.co2_total_g} for j in jobs],
        "energy_joules": round(total_j, 3),
        "energy_wh": round(total_j / 3600.0, 5),
        "co2_operational_g": round(total_op, 6),
        "co2_embodied_g": round(total_em, 6),
        "sci_g_per_pipeline": round(total_op + total_em, 6),
        "method": "Eco CI v5.3.0 (SPECpower curve for GitLab saas-linux-small-amd64, measured CPU utilisation); "
        "I = 579 gCO2e/kWh (Google Cloud 2025, us-east1); SCI = (E*I + M) per pipeline run (ISO/IEC 21031:2024)",
    }


SELF_JOBS = {"green-report", "impact-framework"}  # run after the report; never counted by it


def _median(values: list[float]) -> float:
    v = sorted(values)
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


# When no job of a pipeline was measured and no earlier measurement is at hand: the median power and
# embodied rate Eco CI measured on this runner type (main pipeline 2962840099, 19 October 2026).
RUNNER_W = 3.13
RUNNER_EMBODIED_G_PER_S = 1.45e-4


def full_boundary(
    summary: dict[str, Any],
    pipeline_jobs: list[dict[str, Any]],
    reference: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Model the pipeline's other finished jobs from the power Eco CI measured on its own jobs.

    ``pipeline_jobs`` is the GitLab API list of the pipeline's jobs. When this pipeline measured
    nothing (a change no measured job reads), the power comes from ``reference``, the measured jobs
    of the last report, or else from the runner coefficient. O(jobs log jobs).
    """
    measured = [j for j in summary["jobs"] if j["seconds"] > 0 and j["joules"] > 0]
    names = {j["job"] for j in summary["jobs"]}
    source = "this pipeline"
    if not measured:
        measured = [
            j for j in reference or [] if j.get("seconds", 0) > 0 and j.get("joules", 0) > 0
        ]
        source = "the last measured pipeline"
    if not measured:
        measured = [{"joules": RUNNER_W, "seconds": 1.0, "co2_embodied_g": RUNNER_EMBODIED_G_PER_S}]
        source = "the runner coefficient"
    watts = _median([j["joules"] / j["seconds"] for j in measured])
    embodied_per_s = _median([j["co2_embodied_g"] / j["seconds"] for j in measured])
    grid = next((j["grid_g_per_kwh"] for j in measured if j.get("grid_g_per_kwh")), GRID_G_PER_KWH)
    modelled, not_counted = [], []
    for job in pipeline_jobs:
        name = job.get("name", "")
        if name in names:
            continue
        seconds = float(job.get("duration") or 0)
        if name in SELF_JOBS or job.get("status") not in {"success", "failed"} or not seconds:
            if job.get("status") not in {"skipped", "manual", "created", "canceled"}:
                not_counted.append(name)
            continue
        joules = seconds * watts
        op = joules / 3.6e6 * grid
        em = seconds * embodied_per_s
        modelled.append({"job": name, "seconds": seconds, "joules": round(joules, 1),
                         "co2_operational_g": round(op, 6), "co2_embodied_g": round(em, 6),
                         "co2_total_g": round(op + em, 6)})  # fmt: skip
    modelled.sort(key=lambda r: -r["joules"])
    total_g = float(summary["sci_g_per_pipeline"]) + sum(r["co2_total_g"] for r in modelled)
    total_j = float(summary["energy_joules"]) + sum(r["joules"] for r in modelled)
    return {
        "modelled_jobs": modelled,
        "not_counted": sorted(not_counted),
        "modelled_watts": round(watts, 3),
        "power_source": source,
        "energy_joules_full": round(total_j, 1),
        "energy_wh_full": round(total_j / 3600.0, 5),
        "sci_g_full": round(total_g, 6),
    }


def fetch_pipeline_jobs() -> list[dict[str, Any]]:  # pragma: no cover - network
    """This pipeline's jobs from the GitLab API (public project: no token needed); [] if unavailable."""
    api, project = os.environ.get("CI_API_V4_URL"), os.environ.get("CI_PROJECT_ID")
    pipeline = os.environ.get("CI_PIPELINE_ID")
    if not api or not project or not pipeline:
        return []
    url = f"{api}/projects/{project}/pipelines/{pipeline}/jobs?per_page=100"
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=20) as response:
            data: list[dict[str, Any]] = json.loads(response.read())
            return data
    except Exception as exc:  # the measured report stands on its own
        print(f"could not list this pipeline's jobs ({exc}); measured jobs only", file=sys.stderr)
        return []


def compare(
    summary: dict[str, Any], previous: dict[str, Any] | None, warn_pct: float
) -> list[dict[str, Any]]:
    """Per-job energy against the previous report; ``regressed`` when it grew past ``warn_pct``."""
    if not previous:
        return []
    before = {job: _median(runs) for job, runs in history_of(previous).items() if runs}
    rows = []
    for j in summary["jobs"]:
        prev = before.get(j["job"])
        if not prev or prev < MIN_COMPARABLE_J or not j["joules"]:
            continue
        change = (j["joules"] - prev) / prev * 100.0
        rows.append({"job": j["job"], "joules": j["joules"], "previous_joules": prev,
                     "change_pct": round(change, 1),
                     "regressed": change > warn_pct and j["joules"] - prev > MIN_DELTA_J})  # fmt: skip
    return rows


def history_of(previous: dict[str, Any] | None) -> dict[str, list[float]]:
    """Each job's last measured energies (oldest first) as a previous report recorded them.

    Reports from before the history was kept give their measured jobs as one run each; a report
    that measured nothing carries the last measured jobs forward as ``baseline_jobs``.
    """
    if not previous:
        return {}
    if isinstance(previous.get("history"), dict):
        return {job: [float(v) for v in runs] for job, runs in previous["history"].items()}
    jobs = previous.get("jobs") or previous.get("baseline_jobs") or []
    return {j["job"]: [float(j["joules"])] for j in jobs if j.get("joules")}


def extend_history(
    previous: dict[str, Any] | None, summary: dict[str, Any]
) -> dict[str, list[float]]:
    """The previous history with this report's measured jobs appended, ``HISTORY`` runs per job."""
    history = history_of(previous)
    for j in summary["jobs"]:
        if j["joules"]:
            history[j["job"]] = [*history.get(j["job"], []), float(j["joules"])][-HISTORY:]
    return history


def fetch_previous() -> dict[str, Any] | None:
    """The last green report on the default branch (GitLab job artifacts); None if unavailable."""
    api, project = os.environ.get("CI_API_V4_URL"), os.environ.get("CI_PROJECT_ID")
    if not api or not project:
        return None
    branch = os.environ.get("CI_DEFAULT_BRANCH", "main")
    url = f"{api}/projects/{project}/jobs/artifacts/{branch}/raw/reports/green/report.json?job=green-report"
    request = urllib.request.Request(url)
    if token := os.environ.get("CI_JOB_TOKEN"):
        request.add_header("JOB-TOKEN", token)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data: dict[str, Any] = json.loads(response.read())
            return data
    except Exception as exc:  # no previous report is a normal state, never a failure
        print(f"no previous green report ({exc}); no comparison", file=sys.stderr)
        return None


# Google Cloud 2025 location-based intensity for us-east1 (GitLab hosted runners), as in .gitlab-ci.yml.
GRID_G_PER_KWH = 579.0
IF_PIPELINE = ["energy-kwh", "operational-carbon", "total-carbon", "sci"]
IF_PLUGINS = {
    "energy-kwh": {"method": "Divide", "path": "builtin",
                   "config": {"numerator": "energy-joules", "denominator": 3600000, "output": "energy"}},
    "operational-carbon": {"method": "Multiply", "path": "builtin",
                           "config": {"input-parameters": ["energy", "grid/carbon-intensity"],
                                      "output-parameter": "carbon-operational"}},
    "total-carbon": {"method": "Sum", "path": "builtin",
                     "config": {"input-parameters": ["carbon-operational", "carbon-embodied"],
                                "output-parameter": "carbon"}},
    "sci": {"method": "Sci", "path": "builtin", "config": {"functional-unit": "pipelines"}},
}  # fmt: skip


def impact_manifest(summary: dict[str, Any], timestamp: str) -> dict[str, Any]:
    """The same pipeline SCI as a Green Software Foundation Impact Framework manifest.

    One component per measured job, with the measured energy, the grid intensity and the embodied
    carbon; Impact Framework's own builtins compute SCI = (E * I + M) per pipeline run, so anyone can
    recompute this pipeline's number with ``if-run`` instead of trusting this script.
    """
    children = {
        str(j["job"]): {
            "pipeline": {"compute": IF_PIPELINE},
            "inputs": [
                {
                    "timestamp": timestamp,
                    "duration": max(1, round(float(j["seconds"]))),
                    "energy-joules": j["joules"],
                    "grid/carbon-intensity": j["grid_g_per_kwh"] or GRID_G_PER_KWH,
                    "carbon-embodied": j["co2_embodied_g"],
                    "pipelines": 1,
                }
            ],
        }
        for j in summary["jobs"]
    }
    return {
        "name": "aqualens-pipeline-sci",
        "description": "SCI (ISO/IEC 21031:2024) of one AquaLens CI pipeline from Eco CI measurements",
        "initialize": {"plugins": IF_PLUGINS},
        "aggregation": {"metrics": ["carbon", "sci"], "type": "both"},
        "tree": {"children": children},
    }


def write(summary: dict[str, object], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(summary, indent=2) + "\n")
    if summary["jobs"]:
        # JSON is valid YAML, which Impact Framework reads.
        stamp = os.environ.get("CI_PIPELINE_CREATED_AT") or datetime.now(UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        manifest = impact_manifest(summary, stamp)
        (out / "impact.yml").write_text(json.dumps(manifest, indent=2) + "\n")
    full = f"pipeline_sci_full_gco2e {summary['sci_g_full']}\n" if summary.get("sci_g_full") else ""
    (out / "metrics.txt").write_text(
        f"pipeline_energy_joules {summary['energy_joules']}\n"
        f"pipeline_sci_gco2e {summary['sci_g_per_pipeline']}\n" + full
    )
    rows = "\n".join(
        f"| {j['job']} | {j['seconds']:.0f} | {j['joules']:.1f} | {j['co2_operational_g']:.4f} | "
        f"{j['co2_embodied_g']:.4f} | {j['co2_total_g']:.4f} |"
        for j in summary["jobs"]  # type: ignore[union-attr]
    )
    (out / "summary.md").write_text(
        "### Pipeline energy and carbon (Eco CI)\n\n"
        "| Job | Seconds | Energy (J) | Operational CO₂e (g) | Embodied CO₂e (g) | Total (g) |\n"
        "|---|---|---|---|---|---|\n"
        f"{rows}\n\n"
        + (
            f"**SCI per pipeline run: {summary['sci_g_per_pipeline']} gCO₂e** "
            f"({summary['energy_wh']} Wh). Method: {summary['method']}.\n"
            if summary["jobs"]
            else "**No job of this pipeline was measured by Eco CI** (none of the instrumented "
            "jobs ran), so there is no measured SCI for it; every other job is modelled below.\n"
        )
        + _full_md(summary)
        + _comparison_md(summary.get("comparison"))  # type: ignore[arg-type]
    )


def _full_md(summary: dict[str, Any]) -> str:
    if not summary.get("modelled_jobs"):
        return ""
    rows = "\n".join(
        f"| {r['job']} | {r['seconds']:.0f} | {r['joules']:.1f} | {r['co2_total_g']:.4f} |"
        for r in summary["modelled_jobs"]
    )
    late = ", ".join(summary.get("not_counted") or []) or "none"
    return (
        "\n#### Every other job of the pipeline (modelled)\n\n"
        f"Not wrapped by Eco CI: run time × {summary['modelled_watts']} W, the median power Eco CI "
        f"measured (source: {summary.get('power_source', 'this pipeline')}), and its embodied rate.\n\n"
        "| Job | Seconds | Energy (J, modelled) | Total CO₂e (g) |\n|---|---|---|---|\n"
        f"{rows}\n\n**SCI per pipeline run, every job: {summary['sci_g_full']} gCO₂e** "
        f"({summary['energy_wh_full']} Wh; measured plus modelled). Not counted (they finish after "
        f"this report): {late}.\n"
    )


def _comparison_md(rows: list[dict[str, Any]] | None) -> str:
    if not rows:
        return ""
    lines = "\n".join(
        f"| {r['job']} | {r['previous_joules']:.1f} | {r['joules']:.1f} | {r['change_pct']:+.1f} % | "
        f"{'⚠️ grew' if r['regressed'] else 'ok'} |"
        for r in rows
    )
    return (
        "\n#### Energy against the median of the last default-branch runs\n\n"
        "| Job | Before (J) | Now (J) | Change | |\n|---|---|---|---|---|\n" + lines + "\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eco-dir", type=Path, default=Path("eco"))
    parser.add_argument("--out", type=Path, default=Path("reports/green"))
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="succeed when no job was measured (a merge request pipeline that skipped them all)",
    )
    parser.add_argument("--previous", type=Path, help="a previous report.json to compare against")
    parser.add_argument("--fetch-previous", action="store_true",
                        help="compare against the last report on the default branch (in CI)")  # fmt: skip
    parser.add_argument("--warn-pct", type=float, default=30.0)
    parser.add_argument("--full-boundary", action="store_true",
                        help="also model this pipeline's other finished jobs (in CI)")  # fmt: skip
    parser.add_argument("--pipeline-jobs", type=Path,
                        help="a GitLab API list of the pipeline's jobs, instead of fetching it")  # fmt: skip
    args = parser.parse_args(argv)
    jobs = collect(args.eco_dir)
    boundary = bool(args.pipeline_jobs or args.full_boundary)
    if not jobs:
        print(f"no Eco CI measurements in {args.eco_dir}", file=sys.stderr)
        if not boundary:  # nothing to report
            return 0 if args.allow_empty else 1
    summary = summarise(jobs)
    previous = (
        json.loads(args.previous.read_text()) if args.previous
        else fetch_previous() if args.fetch_previous else None
    )  # fmt: skip
    summary["comparison"] = compare(summary, previous, args.warn_pct)
    summary["history"] = extend_history(previous, summary)
    last_measured = (previous or {}).get("jobs") or (previous or {}).get("baseline_jobs") or []
    if not jobs:
        summary["baseline_jobs"] = last_measured  # the next comparison keeps its baseline
    if boundary:
        listed = (
            json.loads(args.pipeline_jobs.read_text()) if args.pipeline_jobs
            else fetch_pipeline_jobs()
        )  # fmt: skip
        summary.update(full_boundary(summary, listed, last_measured))
    write(summary, args.out)
    print((args.out / "summary.md").read_text())
    regressed = [r["job"] for r in summary["comparison"] if r["regressed"]]  # type: ignore[union-attr]
    if regressed:
        print(
            f"energy grew more than {args.warn_pct:.0f} % in: {', '.join(regressed)}",
            file=sys.stderr,
        )
        return EXIT_REGRESSED
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
