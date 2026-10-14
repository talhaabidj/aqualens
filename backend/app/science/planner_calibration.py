"""Calibrate the sampling planner's uncertainty against NOAA lab samples.

The planner (app.services.planner) needs two numbers: how far the true score may be from the
satellite score at the moment of the look (σ at the look), and how fast that grows with every day
since (drift per day). Both used to be assumptions. This module measures them for the part of the
score that a lab can check: the chlorophyll term (NDCI, 40 % of the score).

Chain, every step published or production code:

    lab chlorophyll-a (µg/L) --Mishra & Mishra 2012, inverted--> equivalent NDCI
    equivalent NDCI --production risk model (score_risk), NDCI contribution--> score points

- **σ at the look**: satellite chlorophyll term minus the lab's, over the frozen match-ups (lab
  sample and clear Sentinel-2 overpass within a day) from before ESA baseline 04.00. The offset era
  is reported separately: it measures the bug, not the method.
- **Drift per day**: pairs of lab samples at the same station 1 to 30 days apart. The squared
  difference of their chlorophyll terms is fitted as ``a + (k · days)²`` by least squares; ``k`` is
  the drift per day. This is the same form the planner uses: σ = sqrt(spread² + (drift · days)²).

Limits, stated wherever the numbers are shown: one basin (western Lake Erie), one component of the
score (turbidity and the other terms are not checked by these labs and are assumed to vary no more),
and Mishra 2012 was fitted on another sensor (MERIS).

    python -m app.science.planner_calibration [--report-dir reports/noaa]

Time complexity O(S²) per station for S samples (pairs within 30 days), O(M) for M match-ups.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from app.models.spectral_index import IndexName
from app.science import noaa

DRIFT_WINDOW_DAYS = (1, 30)
LOOK_ERA = "before 04.00"


def ndci_for_chla(chla: np.ndarray) -> np.ndarray:
    """Invert the Mishra (2012) quadratic on its physical branch; below its minimum, the vertex."""
    a, b, c = noaa.MISHRA_2012
    chla = np.asarray(chla, float)
    disc = np.maximum(b * b - 4 * c * (a - chla), 0.0)
    return (-b + np.sqrt(disc)) / (2 * c)


@lru_cache(maxsize=8192)
def _points(ndci: float) -> float:
    from app.services.indices import IndexAggregate
    from app.services.risk_model import score_risk

    agg = IndexAggregate(IndexName.NDCI, ndci, ndci, ndci, 0.0, 1, "", ["B05", "B04"])
    return score_risk([agg]).contributors["ndci"] * 100.0


def chlorophyll_points(ndci: Iterable[float]) -> np.ndarray:
    """The production risk model's chlorophyll contribution, in score points (0 to 40)."""
    return np.array([_points(round(float(n), 4)) for n in ndci])


def lab_pairs(samples: list[noaa.Sample]) -> tuple[np.ndarray, np.ndarray]:
    """Days apart and chlorophyll-term difference for same-station lab pairs within the window."""
    lo, hi = DRIFT_WINDOW_DAYS
    by_station: dict[str, list[tuple[Any, float]]] = defaultdict(list)
    for s in samples:
        if s.chla is not None and s.chla > 0:
            by_station[s.station].append((s.date, float(s.chla)))
    days, diffs = [], []
    for rows in by_station.values():
        rows.sort()
        pts = chlorophyll_points(ndci_for_chla(np.array([r[1] for r in rows])))
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                dt = (rows[j][0] - rows[i][0]).days
                if dt > hi:
                    break
                if dt >= lo:
                    days.append(dt)
                    diffs.append(pts[j] - pts[i])
    return np.array(days, float), np.array(diffs, float)


def fit_drift(days: np.ndarray, diffs: np.ndarray) -> dict[str, Any]:
    """Least squares of diff² = a + k²·days² with a, k² >= 0; returns k (points per day)."""
    x, y = days**2, diffs**2
    design = np.column_stack([np.ones_like(x), x])
    (a, k2), *_ = np.linalg.lstsq(design, y, rcond=None)
    a, k2 = max(float(a), 0.0), max(float(k2), 0.0)
    bins = []
    for lo, hi in ((1, 7), (8, 14), (15, 21), (22, 30)):
        m = (days >= lo) & (days <= hi)
        if m.any():
            bins.append(
                {
                    "days": f"{lo}-{hi}",
                    "pairs": int(m.sum()),
                    "rms_points": round(float(np.sqrt(np.mean(diffs[m] ** 2))), 2),
                }
            )
    return {
        "pairs": int(days.size),
        "drift_points_per_day": round(float(np.sqrt(k2)), 2),
        "short_gap_spread_points": round(float(np.sqrt(a)), 2),
        "by_gap": bins,
    }


def look_spread(matchups: list[noaa.MatchUp]) -> dict[str, Any]:
    """Satellite minus lab chlorophyll term at the look, per processing era."""
    out: dict[str, Any] = {}
    for era in sorted({m.era for m in matchups}):
        rows = [m for m in matchups if m.era == era]
        d = chlorophyll_points([m.ndci for m in rows]) - chlorophyll_points(
            ndci_for_chla(np.array([m.chla for m in rows]))
        )
        out[era] = {
            "n": len(rows),
            "rms_points": round(float(np.sqrt(np.mean(d * d))), 2),
            "bias_points": round(float(np.mean(d)), 2),
        }
    return out


def calibrate(
    samples: list[noaa.Sample] | None = None, matchups: list[noaa.MatchUp] | None = None
) -> dict[str, Any]:
    samples = noaa.load_samples() if samples is None else samples
    matchups = noaa.evaluate() if matchups is None else matchups
    drift = fit_drift(*lab_pairs(samples))
    look = look_spread(matchups)
    return {
        "sigma_at_look_points": look[LOOK_ERA]["rms_points"],
        "drift_points_per_day": drift["drift_points_per_day"],
        "look": look,
        "drift": drift,
        "component": "chlorophyll (NDCI, 40 % of the score)",
        "source": "NOAA GLERL / CIGLR western Lake Erie lab samples; Mishra & Mishra (2012)",
        "limits": (
            "One basin; the chlorophyll part of the score only (other terms assumed to vary no "
            "more); Mishra 2012 was fitted on MERIS, not Sentinel-2."
        ),
    }


def markdown(cal: dict[str, Any]) -> str:
    era = cal["look"][LOOK_ERA]
    lines = [
        "### Sampling-planner calibration (NOAA lab samples)",
        "",
        f"- Spread at the look: **{cal['sigma_at_look_points']} points** "
        f"(satellite vs lab chlorophyll term, {era['n']} match-ups before baseline 04.00, "
        f"bias {era['bias_points']}).",
        f"- Drift: **{cal['drift_points_per_day']} points per day** "
        f"({cal['drift']['pairs']} same-station lab pairs 1-30 days apart).",
        "",
        "| Days apart | Pairs | RMS change (points) |",
        "|---|---|---|",
        *(f"| {b['days']} | {b['pairs']} | {b['rms_points']} |" for b in cal["drift"]["by_gap"]),
        "",
        f"Limits: {cal['limits']}",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report-dir", type=Path, default=Path("reports/noaa"))
    args = parser.parse_args(argv)
    cal = calibrate()
    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "planner_calibration.json").write_text(json.dumps(cal, indent=2) + "\n")
    text = markdown(cal)
    (args.report_dir / "planner_calibration.md").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
