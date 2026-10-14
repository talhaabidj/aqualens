"""Aggregate Eco CI measurements of one pipeline into an SCI report.

Every CI job is wrapped with Eco CI, which estimates the job's CPU energy from measured CPU utilisation
and a SPECpower curve for the GitLab hosted runner, and writes ``metrics.txt`` (GitLab metrics format)
and ``eco-ci-output.txt`` (incl. operational and embodied CO2e). Each job copies both into
``eco/<job>.metrics.txt`` / ``eco/<job>.output.txt``; this script reads them all and reports:

- per job: duration, energy (J), operational CO2e, embodied CO2e
- per pipeline (functional unit R = one pipeline run):  SCI = (E·I + M) / R

Outputs ``reports/green/report.json``, ``summary.md`` and ``metrics.txt`` (GitLab metrics report, so
merge requests show the change against the target branch in the widget).

Usage: python ci/green_report.py [--eco-dir eco] [--out reports/green]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

_METRIC = re.compile(r'^"(?P<job>[^:]+): (?P<name>[^"]+):"\s+(?P<value>[-0-9.eE]+)\s*$')
_CO2_ENERGY = re.compile(r"CO₂ from energy is:\s*([0-9.eE-]+)\s*g")
_CO2_EMBODIED = re.compile(r"CO₂ from manufacturing \(embodied carbon\) is:\s*([0-9.eE-]+)\s*g")
_INTENSITY = re.compile(r"for this location:\s*(?:<b>)?([0-9.]+)\s*gCO₂eq/kWh")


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


def write(summary: dict[str, object], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "metrics.txt").write_text(
        f"pipeline_energy_joules {summary['energy_joules']}\n"
        f"pipeline_sci_gco2e {summary['sci_g_per_pipeline']}\n"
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
        f"**SCI per pipeline run: {summary['sci_g_per_pipeline']} gCO₂e** "
        f"({summary['energy_wh']} Wh). Method: {summary['method']}.\n"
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
    args = parser.parse_args(argv)
    jobs = collect(args.eco_dir)
    if not jobs:
        print(f"no Eco CI measurements in {args.eco_dir}", file=sys.stderr)
        return 0 if args.allow_empty else 1
    summary = summarise(jobs)
    write(summary, args.out)
    print((args.out / "summary.md").read_text())
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
