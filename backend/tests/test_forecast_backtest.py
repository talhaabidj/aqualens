"""Persistence as a forecast, checked against consecutive lab samples at the same station."""

from __future__ import annotations

from app.science import forecast_backtest as fb
from app.science.noaa import MatchUp, estimate_chla


def _ndci_for(chla: float) -> float:
    lo, hi = -0.2, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if float(estimate_chla(__import__("numpy").asarray([mid]))[0]) < chla:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def m(day: str, station: str, lab: float, sat: float) -> MatchUp:
    return MatchUp(
        f"{day}_{station}", "item", "05.00", "x", lab, None, _ndci_for(sat), 50.0, "medium"
    )


def test_pairs_are_consecutive_samples_at_one_station_within_the_window():
    rows = [
        m("2020-07-01", "a", 5, 5),
        m("2020-07-08", "a", 15, 6),  # 7 days: paired with the 1st
        m("2020-08-20", "a", 30, 30),  # 43 days: not paired
        m("2020-08-22", "a", 28, 29),  # 2 days: too close
        m("2020-07-01", "b", 1, 1),
        m("2020-07-15", "b", 2, 2),  # 14 days: paired
    ]
    ps = fb.pairs(rows)
    assert [(a.name, b.name) for a, b in ps] == [
        ("2020-07-01_a", "2020-07-08_a"),
        ("2020-07-01_b", "2020-07-15_b"),
    ]


def test_persistence_is_scored_against_the_later_lab_band_beside_its_two_baselines():
    rows = [
        # station a: sat says 5 (band 0) at t1; lab later is 15 (band 1): persistence miss,
        # lab persistence (5 -> band 0) miss, nowcast (sat 14 at t2 -> band 1) hit.
        m("2020-07-01", "a", 5, 5),
        m("2020-07-08", "a", 15, 14),
        # station b: sat 30 at t1 (band 2); lab later 28 (band 2): hit; lab earlier 2 (band 0): miss.
        m("2020-07-01", "b", 2, 30),
        m("2020-07-08", "b", 28, 1),  # nowcast 1 -> band 0: miss
    ]
    r = fb.backtest(rows)
    assert r["pairs"] == 2 and r["stations"] == 2 and r["gap_days_median"] == 7
    assert r["persistence"]["rate"] == 0.5
    assert r["lab_persistence"]["rate"] == 0.0
    assert r["nowcast"]["rate"] == 0.5
    assert r["persistence"]["ci95"][0] <= 0.5 <= r["persistence"]["ci95"][1]
    assert r["persistence"]["median_abs_error_ug_l"] > 0
    assert "Persistence" in fb.markdown("NOAA", r)
    assert fb.backtest([]) == {"pairs": 0, "window_days": [3, 14]}
    assert "No station was sampled twice" in fb.markdown("X", {"pairs": 0})
