"""Does AquaLens tell a field team where to sample first? Checked against lab samples.

AquaLens's promise is an order: which water to sample first. The lab truth sets (NOAA, GLORIA)
contain days on which one survey sampled several stations of the same water body; on those days
the lab found some stations worse than others. This module asks, for every such day with at least
three matched stations and at least one at WHO alert level 1 (12 µg/L chlorophyll-a):

- would sampling the station AquaLens scores highest have found **alert-level water**, and how often
  would a station picked at random have done so;
- would it have found **the worst station of that day** (highest lab chlorophyll-a), against the
  1-in-n chance of a random pick;
- **with a budget of k samples a day**, visiting stations in AquaLens's order, on what share of days
  the worst station is among them, against a random order; and how many samples a day each order
  needs to catch the worst station on 8 days in 10. That is a budget a team can plan (the worst
  station is only known once every station is sampled, so stopping at it is not); at a lab price per
  sample (microcystin by ELISA costs about US$100–140) the difference is money;
- **sampling until the first alert-level result** (recognisable on the spot): how many samples that
  takes in AquaLens's order against a random one;
- where the worst station comes in the visiting order, on average: a rank measure, not a saving.

Ties in the score share the pick (the expected result over the tied stations), so ties are never
counted as wins. For sample counts, stations with equal scores are visited in a random order: the
expected position of the first target in a group of g stations holding t targets is (g + 1)/(t + 1),
the same formula that gives a random order's expectation over the whole day. 95 % intervals by bootstrap over days (2,000 resamples, fixed seed). No parameter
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


# A lab price per sample, to put samples saved in money: total microcystins by ELISA, US$136
# (the analytical cost per sample reported by a Toronto Metropolitan University thesis on
# microcystin methods; commercial and university labs list US$100–140). LC-MS/MS costs about US$365.
ELISA_USD = 136.0
BUDGET_COVERAGE = 0.8  # catch the day's worst station on 8 days in 10
MAX_BUDGET = 8


def within(score: np.ndarray, target: np.ndarray, k: int) -> float:
    """Probability that a ``target`` station is among the first ``k`` sampled, visiting stations
    from the highest score down with ties in a random order. A group of g tied stations holding t
    targets, of which only m fit in the budget, misses them all with probability C(g−t, m)/C(g, m).
    """
    from math import comb

    seen = 0
    for value in np.unique(score)[::-1]:
        group = score == value
        size, hits = int(group.sum()), int(target[group].sum())
        if seen + size <= k:
            if hits:
                return 1.0
            seen += size
            continue
        room = k - seen
        if room <= 0 or not hits:
            return 0.0
        return 1.0 - comb(size - hits, room) / comb(size, room)
    return 0.0


def expected_first(score: np.ndarray, target: np.ndarray) -> float:
    """Expected number of samples, visiting stations from the highest score down (ties in a random
    order), until the first ``target`` station is sampled. ``target`` must hold at least one True.
    """
    seen = 0.0
    for value in np.unique(score)[::-1]:
        group = score == value
        hits = int(target[group].sum())
        size = int(group.sum())
        if hits:
            return seen + (size + 1) / (hits + 1)
        seen += size
    raise ValueError("no target station")


def _worst(group: list[MatchUp]) -> np.ndarray:
    chla = np.array([m.chla for m in group])
    return np.asarray(chla == chla.max())


def _day_scores(group: list[MatchUp]) -> tuple[float, ...]:
    """(top pick at alert level, random at alert level, top pick is worst, random is worst,
    samples to the worst in AquaLens's order, in a random order, samples to an alert-level station in
    AquaLens's order, in a random order)."""
    alert = np.array([m.chla >= ALERT_UG_L for m in group])
    chla = np.array([m.chla for m in group])
    score = np.array([m.score for m in group])
    top = score == score.max()  # tied best scores share the pick
    worst = chla == chla.max()
    flat = np.zeros_like(score)  # a random order: every station tied
    return (
        float(alert[top].mean()),
        float(alert.mean()),
        float(worst[top].mean()),
        float(worst.mean()),
        expected_first(score, worst),
        expected_first(flat, worst),
        expected_first(score, alert),
        expected_first(flat, alert),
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
    rows = np.array([_day_scores(g) for g in days])  # days x 8
    budgets = range(1, MAX_BUDGET + 1)
    scored = [(np.array([m.score for m in g]), _worst(g)) for g in days]
    # Per day: is the worst station within a budget of k samples? days x budgets x (AquaLens, random)
    hit = np.array(
        [
            [[within(score, worst, k), within(np.zeros(len(score)), worst, k)] for k in budgets]
            for score, worst in scored
        ]
    )
    curve = hit.mean(axis=0)  # budgets x 2

    def first_k(cover: np.ndarray) -> np.ndarray:
        """Smallest budget reaching the coverage, along the budget axis (MAX_BUDGET + 1 if none)."""
        ok = cover >= BUDGET_COVERAGE
        return np.where(ok.any(axis=-2), ok.argmax(axis=-2) + 1, MAX_BUDGET + 1)

    need = first_k(curve)  # (AquaLens, random)

    def needed(col: int) -> int | None:
        return int(need[col]) if need[col] <= MAX_BUDGET else None

    rng = np.random.default_rng(SEED)
    picks = rng.integers(0, len(days), size=(BOOTSTRAP, len(days)))
    means = rows[picks].mean(axis=1)  # resamples x 8
    lo, hi = np.percentile(means, [2.5, 97.5], axis=0)
    boot = first_k(hit[picks].mean(axis=1))  # resamples x 2
    need_lo, need_hi = np.percentile(boot[:, 1] - boot[:, 0], [2.5, 97.5])
    # Samples saved per survey day (random order minus AquaLens order), resampled by day as well.
    saved = np.stack([rows[:, 5] - rows[:, 4], rows[:, 7] - rows[:, 6]], axis=1)
    saved_means = saved[picks].mean(axis=1)
    saved_lo, saved_hi = np.percentile(saved_means, [2.5, 97.5], axis=0)

    def samples(aq: int, rand: int, k: int) -> dict[str, Any]:
        return {
            "aqualens": round(float(rows[:, aq].mean()), 2),
            "random": round(float(rows[:, rand].mean()), 2),
            "saved": round(float(saved[:, k].mean()), 2),
            "saved_ci95": [round(float(saved_lo[k]), 2), round(float(saved_hi[k]), 2)],
        }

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
        "samples_to_worst": samples(4, 5, 0),
        "samples_to_alert": samples(6, 7, 1),
        "worst_within": {
            "k": list(budgets),
            "aqualens": [round(float(c), 3) for c in curve[:, 0]],
            "random": [round(float(c), 3) for c in curve[:, 1]],
        },
        "budget": {
            "coverage": BUDGET_COVERAGE,
            "aqualens": needed(0),
            "random": needed(1),
            # whole samples: round the interval outward, so every report shows the same bounds
            "saved_ci95": [float(np.floor(need_lo)), float(np.ceil(need_hi))],
        },
        "usd_per_sample": ELISA_USD,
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
        f"{result['random_pick_is_worst']:.0%}).{samples_line(result)}\n"
    )


def samples_line(result: dict[str, Any]) -> str:
    """The sampling budget as one or two sentences (empty when the result predates it)."""
    b, a = result.get("budget"), result.get("samples_to_alert")
    if not b or not a:
        return ""
    usd = result.get("usd_per_sample", ELISA_USD)
    line = ""
    if b["aqualens"] and b["random"]:
        saved = b["random"] - b["aqualens"]
        line = (
            f" To catch the day's worst station on {b['coverage']:.0%} of days, AquaLens's order needs "
            f"{b['aqualens']} sample(s) a day and a random order {b['random']}: {saved} fewer "
            f"(95 % CI {b['saved_ci95'][0]:.0f} to {b['saved_ci95'][1]:.0f}), about "
            f"US${saved * usd:,.0f} a survey day at US${usd:.0f} an ELISA test."
        )
    return line + (
        f" Sampling until the first alert-level result took {a['aqualens']:.2f} samples against "
        f"{a['random']:.2f} ({a['saved']:.2f} fewer, 95 % CI {a['saved_ci95'][0]:.2f} to "
        f"{a['saved_ci95'][1]:.2f})."
    )
