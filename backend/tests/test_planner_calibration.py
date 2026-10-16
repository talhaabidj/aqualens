"""The planner's uncertainty constants are measured, and stay equal to the measurement."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from app.science import noaa
from app.science import planner_calibration as pc
from app.services import hazard, planner


@pytest.fixture(scope="module")
def calibration() -> dict:
    return pc.calibrate()


def test_planner_constants_equal_the_noaa_fit(calibration):
    # If the frozen NOAA data or the production risk model change, re-run
    # `python -m app.science.planner_calibration` and update app/services/planner.py.
    assert round(calibration["sigma_at_look_points"], 1) == planner.SIGMA_DEFAULT
    assert round(calibration["drift_points_per_day"], 2) == planner.DRIFT_PER_DAY
    look = calibration["look"][pc.LOOK_ERA]
    assert look["n"] >= 100 and calibration["drift"]["pairs"] >= 1000


def test_the_offset_era_is_measured_separately_and_no_longer_worse(calibration):
    """Before the BOA offset fix the post-2022 looks were far worse; now the eras agree within 10 %."""
    look = calibration["look"]
    offset_era, before = (
        look["04.00 onwards (offset)"]["rms_points"],
        look[pc.LOOK_ERA]["rms_points"],
    )
    assert offset_era <= 1.1 * before


def test_inverse_mishra_round_trips_on_the_physical_branch():
    chla = np.array([5.0, 12.0, 24.0, 80.0])
    assert noaa.estimate_chla(pc.ndci_for_chla(chla)) == pytest.approx(chla, rel=1e-6)
    below_minimum = pc.ndci_for_chla(np.array([1.0]))
    _a, b, c = hazard.MISHRA_2012
    assert below_minimum[0] == pytest.approx(-b / (2 * c))


def test_chlorophyll_points_are_the_production_hazard_from_chlorophyll():
    # WHO anchors: 12 µg/L (NDCI ≈ -0.025) starts medium (33 points), 24 µg/L (≈ 0.09) starts high.
    medium_edge, high_edge = pc.ndci_for_chla(np.array([12.0, 24.0]))
    assert pc.chlorophyll_points([medium_edge, high_edge]).tolist() == pytest.approx(
        [100 / 3, 200 / 3], abs=0.01
    )
    assert pc.chlorophyll_points([-0.3, 0.9]).tolist() == pytest.approx([0.0, 100.0])
    assert pc.chlorophyll_points([0.2])[0] == pytest.approx(
        hazard.hazard(0.2, float("nan"), float("nan")) * 100
    )


def test_drift_fit_recovers_a_known_rate():
    rng = np.random.default_rng(7)
    days = rng.integers(1, 31, 5000).astype(float)
    diffs = rng.normal(0.0, np.sqrt(9.0 + (0.5 * days) ** 2))
    fit = pc.fit_drift(days, diffs)
    assert fit["drift_points_per_day"] == pytest.approx(0.5, abs=0.05)
    assert fit["short_gap_spread_points"] == pytest.approx(3.0, abs=0.5)


def _sample(day: int, station: str, chla: float) -> noaa.Sample:
    return noaa.Sample(date(2020, 7, day), station, 41.7, -83.2, chla, None, False, "x")


def test_lab_pairs_stay_within_a_station_and_the_window():
    samples = [_sample(1, "WE2", 10.0), _sample(5, "WE2", 20.0), _sample(5, "WE4", 30.0)]
    days, _ = pc.lab_pairs([*samples, _sample(2, "WE4", 30.0)])
    assert sorted(days.tolist()) == [3.0, 4.0]
