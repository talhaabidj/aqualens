"""Does AquaLens tell a field team where to sample first? Checked against lab samples.

AquaLens's promise is an order: which water to sample first. The lab truth sets (NOAA, GLORIA)
contain days on which one survey sampled several stations of the same water body; on those days
the lab found some stations worse than others. This module asks, for every such day with at least
three matched stations and at least one at WHO alert level 1 (12 µg/L chlorophyll-a):

- would sampling the station AquaLens scores highest have found **alert-level water**, and how often
  would a station picked at random have done so;
- would it have found **the worst station of that day** (highest lab chlorophyll-a), against the
  1-in-n chance of a random pick.

Ties in the score share the pick (the expected result over the tied stations), so ties are never
counted as wins. 95 % intervals by bootstrap over days (2,000 resamples, fixed seed). No parameter
is fitted here; it reads the same match-ups the lab truth reports use. O(M + B·D) for M match-ups,
D days and B resamples.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

from app.science.noaa import BOOTSTRAP, SEED, MatchUp
from app.services.hazard import WHO_CHLA_BANDS_UG_L

ALERT_UG_L = WHO_CHLA_BANDS_UG_L[0]  # WHO alert level 1
MIN_STATIONS = 3


def _day_scores(group: list[MatchUp]) -> tuple[float, float, float, float]:
    """(top pick at alert level, random at alert level, top pick is worst, random is worst)."""
    alert = np.array([m.chla >= ALERT_UG_L for m in group], dtype=float)
    chla = np.array([m.chla for m in group])
    score = np.array([m.score for m in group])
    top = score == score.max()  # tied best scores share the pick
    worst = chla == chla.max()
    return (
        float(alert[top].mean()),
        float(alert.mean()),
        float(worst[top].mean()),
        float(worst.mean()),
    )


def backtest(
    matchups: Iterable[MatchUp], key: Callable[[MatchUp], Any] = lambda m: m.name[:10]
) -> dict[str, Any]:
    """Pick-first results over survey days; ``key`` groups match-ups into one survey."""
    groups: dict[Any, list[MatchUp]] = defaultdict(list)
    for m in matchups:
        groups[key(m)].append(m)
    days = [
        g
        for g in groups.values()
        if len(g) >= MIN_STATIONS and any(m.chla >= ALERT_UG_L for m in g)
    ]
    if not days:
        return {"days": 0}
    rows = np.array([_day_scores(g) for g in days])  # days x 4
    rng = np.random.default_rng(SEED)
    picks = rng.integers(0, len(days), size=(BOOTSTRAP, len(days)))
    means = rows[picks].mean(axis=1)  # resamples x 4
    lo, hi = np.percentile(means, [2.5, 97.5], axis=0)

    def rate(i: int) -> dict[str, Any]:
        return {
            "rate": round(float(rows[:, i].mean()), 3),
            "ci95": [round(float(lo[i]), 3), round(float(hi[i]), 3)],
        }

    return {
        "days": len(days),
        "stations_per_day": round(float(np.mean([len(g) for g in days])), 1),
        "top_pick_at_alert_level": rate(0),
        "random_pick_at_alert_level": round(float(rows[:, 1].mean()), 3),
        "top_pick_is_worst": rate(2),
        "random_pick_is_worst": round(float(rows[:, 3].mean()), 3),
        "alert_ug_l": ALERT_UG_L,
    }


def markdown(name: str, result: dict[str, Any]) -> str:
    if not result.get("days"):
        return f"{name}: no survey day with {MIN_STATIONS}+ matched stations and an alert-level sample.\n"
    a, w = result["top_pick_at_alert_level"], result["top_pick_is_worst"]
    return (
        f"**Where to sample first, {name}** ({result['days']} survey days, "
        f"{result['stations_per_day']} stations a day): the station AquaLens scores highest was at "
        f"WHO alert level 1 on {a['rate']:.0%} of days (95 % CI {a['ci95'][0]:.0%} to {a['ci95'][1]:.0%}; "
        f"a random station {result['random_pick_at_alert_level']:.0%}) and was the worst station of "
        f"the day on {w['rate']:.0%} (95 % CI {w['ci95'][0]:.0%} to {w['ci95'][1]:.0%}; random "
        f"{result['random_pick_is_worst']:.0%}).\n"
    )
