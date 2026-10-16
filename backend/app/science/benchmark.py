"""Benchmark of the production science on the frozen reference scenes (offline, in CI).

Times each stage of an assessment's science on every golden scene, ``repeats`` times, and reports
the median and 95th percentile per stage plus the input size: reflectance (``bandstack``), the six
indices and the water test (``indices``), the score (``score``), and the confidence with its pixel
bootstrap (``confidence``). The first pass over a scene is a warm-up and is not counted, so the
numbers describe steady-state compute, not imports.

What it is for: a change that makes the science slower shows up on the merge request (GitLab
metrics report: ``science_<stage>_p50_ms`` against the target branch) before it reaches users.
It is a report, not a gate: shared runners vary, so a person judges a change. It does not time the
live satellite reads (network); those were benchmarked separately (docs/green.md).

Usage: python -m app.science.benchmark [--repeats 5] [--report-dir reports/benchmark]
Time complexity O(R x S x P) for R repeats, S scenes, P pixels per scene.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from app.science.golden import GOLDEN_DIR, load_sites
from app.science.scene import SceneCut

STAGES = ("bandstack", "indices", "score", "confidence")


def _timed(fn: Callable[[], Any]) -> tuple[Any, float]:
    t0 = time.perf_counter()
    out = fn()
    return out, (time.perf_counter() - t0) * 1000.0


def time_scene(cut: SceneCut) -> dict[str, float]:
    """Milliseconds per stage for one pass of the production science over one scene."""
    from app.services.confidence import assess
    from app.services.indices import compute_all
    from app.services.risk_model import score_risk
    from app.services.satellite.planetary_provider import bandstack_from_cut

    stack, t_stack = _timed(lambda: bandstack_from_cut(cut))
    bundle, t_idx = _timed(lambda: compute_all(stack))
    _, t_score = _timed(lambda: score_risk(bundle.aggregates))
    _, t_conf = _timed(lambda: assess(stack, bundle))
    return {"bandstack": t_stack, "indices": t_idx, "score": t_score, "confidence": t_conf}


def run(golden_dir: Path = GOLDEN_DIR, repeats: int = 5) -> dict[str, Any]:
    samples: dict[str, list[float]] = {s: [] for s in (*STAGES, "total")}
    scenes, input_bytes, pixels = 0, 0, 0
    for site in load_sites():
        base = golden_dir / site.id
        if not base.with_suffix(".npz").exists():
            continue
        cut = SceneCut.load(base)
        scenes += 1
        input_bytes += base.with_suffix(".npz").stat().st_size
        pixels += int(np.prod(cut.grids["B04"].shape))
        time_scene(cut)  # warm-up, not counted
        for _ in range(repeats):
            stage_ms = time_scene(cut)
            for stage, ms in stage_ms.items():
                samples[stage].append(ms)
            samples["total"].append(sum(stage_ms.values()))
    stats = {
        stage: {
            "p50_ms": round(float(np.percentile(v, 50)), 2),
            "p95_ms": round(float(np.percentile(v, 95)), 2),
            "max_ms": round(float(np.max(v)), 2),
        }
        for stage, v in samples.items()
        if v
    }
    return {
        "scenes": scenes,
        "repeats": repeats,
        "passes": scenes * repeats,
        "input_bytes": input_bytes,
        "pixels_10m": pixels,
        "stages": stats,
        "unit": "milliseconds per scene, steady state (warm-up pass excluded)",
    }


def write(report: dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "metrics.txt").write_text(
        "".join(
            f"science_{stage}_p50_ms {s['p50_ms']}\nscience_{stage}_p95_ms {s['p95_ms']}\n"
            for stage, s in report["stages"].items()
        )
    )
    rows = "\n".join(
        f"| {stage} | {s['p50_ms']} | {s['p95_ms']} | {s['max_ms']} |"
        for stage, s in report["stages"].items()
    )
    (out / "summary.md").write_text(
        "### Science benchmark (reference scenes, offline)\n\n"
        f"{report['scenes']} scenes, {report['repeats']} passes each; "
        f"{report['pixels_10m']:,} pixels at 10 m; {report['input_bytes'] / 1e6:.1f} MB of frozen input.\n\n"
        "| Stage | p50 (ms) | p95 (ms) | max (ms) |\n|---|---|---|---|\n"
        f"{rows}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.science.benchmark")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--report-dir", type=Path, default=Path("reports/benchmark"))
    args = parser.parse_args(argv)
    report = run(repeats=args.repeats)
    if not report["scenes"]:
        print("no reference scenes found", file=sys.stderr)
        return 1
    write(report, args.report_dir)
    print((args.report_dir / "summary.md").read_text())
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
