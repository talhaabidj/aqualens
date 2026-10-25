"""Can the last satellite look say what the next lab sample will be? Checked against the lab.

The honest answer to "can AquaLens forecast?" is measured, not promised: whether next week's sample
will be in the WHO band the satellite estimated at the last look. The lab truth sets hold stations
sampled week after week, so this module asks, for every pair of consecutive match-ups at one
station between MIN_GAP and MAX_GAP days apart:

- **persistence**: was the lab result at the later date in the WHO band the satellite estimated at
  the earlier one, and how far off was the estimate (median absolute error, µg/L);
- **lab persistence**: the same, from the earlier *lab* result, which is what a sampler could do
  without any satellite; the satellite earns its place only where it is not far behind this;
- **nowcast**: the satellite estimate on the later date itself, the ceiling for any forecast built
  on the estimate.

Bands are the WHO (2021) chlorophyll-a alert levels (12 and 24 µg/L). 95 % intervals by bootstrap
over pairs (fixed seed). No parameter is fitted. O(M log M + B·P) for M match-ups, P pairs and B
resamples. The product shows the persistence rate beside a water body's latest look, as the
measured meaning of "likely the same next week".
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from itertools import pairwise
from typing import Any

import numpy as np

from app.science.noaa import BOOTSTRAP, SEED, MatchUp, estimate_chla, who_band

MIN_GAP, MAX_GAP = 3, 14


def _split(name: str) -> tuple[date, str] | None:
    """(sample date, station) from a match-up name ``YYYY-MM-DD_STATION``; None otherwise."""
    day, _, station = name.partition("_")
    try:
        return date.fromisoformat(day), station
    except ValueError:
        return None


def pairs(matchups: list[MatchUp]) -> list[tuple[MatchUp, MatchUp]]:
    """Consecutive match-ups at one station, MIN_GAP to MAX_GAP days apart."""
    by_station: dict[str, list[tuple[date, MatchUp]]] = defaultdict(list)
    for m in matchups:
        parsed = _split(m.name)
        if parsed is None:
            continue
        day, station = parsed
        by_station[station].append((day, m))
    out = []
    for rows in by_station.values():
        rows.sort(key=lambda r: r[0])
        for (d1, m1), (d2, m2) in pairwise(rows):
            gap = (d2 - d1).days
            if MIN_GAP <= gap <= MAX_GAP:
                out.append((m1, m2))
    return out


def _day(m: MatchUp) -> date:
    parsed = _split(m.name)
    assert parsed is not None  # only paired match-ups reach here
    return parsed[0]


def _station(m: MatchUp) -> str:
    parsed = _split(m.name)
    assert parsed is not None
    return parsed[1]


def _band(chla: float) -> int:
    return int(who_band(np.asarray([chla]))[0])


def _rate(hits: np.ndarray, rng: np.random.Generator) -> dict[str, Any]:
    n = len(hits)
    if n == 0:
        return {"rate": None, "ci95": None}
    draws = rng.integers(0, n, size=(BOOTSTRAP, n))
    boot = hits[draws].mean(axis=1)
    return {
        "rate": round(float(hits.mean()), 3),
        "ci95": [
            round(float(np.percentile(boot, 2.5)), 3),
            round(float(np.percentile(boot, 97.5)), 3),
        ],
    }


def backtest(matchups: list[MatchUp]) -> dict[str, Any]:
    ps = pairs(matchups)
    if not ps:
        return {"pairs": 0, "window_days": [MIN_GAP, MAX_GAP]}
    rng = np.random.default_rng(SEED)
    lab_later = np.array([m2.chla for _, m2 in ps])
    sat_earlier = np.array([float(estimate_chla(np.asarray([m1.ndci]))[0]) for m1, _ in ps])
    sat_later = np.array([float(estimate_chla(np.asarray([m2.ndci]))[0]) for _, m2 in ps])
    lab_earlier = np.array([m1.chla for m1, _ in ps])
    later_band = np.array([_band(c) for c in lab_later])
    gaps = np.array([(_day(m2) - _day(m1)).days for m1, m2 in ps])

    def hits_of(estimate: np.ndarray) -> np.ndarray:
        return np.asarray(np.array([_band(c) for c in estimate]) == later_band, dtype=float)

    def block(estimate: np.ndarray) -> dict[str, Any]:
        return {
            **_rate(hits_of(estimate), rng),
            "median_abs_error_ug_l": round(float(np.median(np.abs(estimate - lab_later))), 1),
        }

    # The two guesses are scored on the same pairs, so the honest comparison is paired: the
    # bootstrap of the per-pair difference in hits, not two separate intervals held side by side.
    paired = _rate(hits_of(sat_earlier) - hits_of(lab_earlier), rng)
    return {
        "pairs": len(ps),
        "window_days": [MIN_GAP, MAX_GAP],
        "stations": len({_station(m1) for m1, _ in ps}),
        "gap_days_median": float(np.median(gaps)),
        "persistence": block(sat_earlier),
        "lab_persistence": block(lab_earlier),
        "nowcast": block(sat_later),
        "persistence_minus_lab": {"difference": paired["rate"], "ci95": paired["ci95"]},
    }


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.0f} %"


def markdown(title: str, result: dict[str, Any]) -> str:
    if not result.get("pairs"):
        return f"### {title}: forecast\n\nNo station was sampled twice within {MAX_GAP} days.\n"
    p, lp, nc = result["persistence"], result["lab_persistence"], result["nowcast"]
    d = result["persistence_minus_lab"]
    return (
        f"### {title}: can the last look say what the next sample will be?\n\n"
        f"{result['pairs']} pairs of consecutive samples at {result['stations']} stations, "
        f"{MIN_GAP} to {MAX_GAP} days apart (median {result['gap_days_median']:.0f} days).\n\n"
        "| Forecast of the later sample's WHO band | Right | 95 % CI | Median error (µg/L) |\n"
        "|---|---|---|---|\n"
        f"| **Persistence**: the satellite estimate at the earlier look | {_pct(p['rate'])} | "
        f"{_pct(p['ci95'][0])} to {_pct(p['ci95'][1])} | {p['median_abs_error_ug_l']} |\n"
        f"| Lab persistence: the earlier lab result itself | {_pct(lp['rate'])} | "
        f"{_pct(lp['ci95'][0])} to {_pct(lp['ci95'][1])} | {lp['median_abs_error_ug_l']} |\n"
        f"| Nowcast: the satellite estimate on the later date (the ceiling) | {_pct(nc['rate'])} | "
        f"{_pct(nc['ci95'][0])} to {_pct(nc['ci95'][1])} | {nc['median_abs_error_ug_l']} |\n\n"
        f"Persistence minus the lab's own last result, paired over the same pairs: "
        f"{d['difference'] * 100:+.0f} points (95 % CI {d['ci95'][0] * 100:+.0f} to "
        f"{d['ci95'][1] * 100:+.0f}).\n\n"
        'No model is fitted: this is what "likely the same next week" is worth, measured.\n'
    )
