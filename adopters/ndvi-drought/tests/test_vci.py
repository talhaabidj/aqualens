"""The drought scorer itself (the Science Gate checks its outputs on the golden cases)."""

from __future__ import annotations

import math

import pytest

from drought.vci import drought_class, score, vci


def test_vci_spans_the_historical_range():
    assert vci(0.2, 0.2, 0.6) == 0.0
    assert vci(0.6, 0.2, 0.6) == 100.0
    assert vci(0.4, 0.2, 0.6) == pytest.approx(50.0)


def test_values_outside_the_range_are_clipped_and_bad_pixels_skipped():
    assert vci(0.9, 0.2, 0.6) == 100.0
    assert vci(0.1, 0.2, 0.6) == 0.0
    assert vci(0.4, 0.3, 0.3) is None  # no historical range
    assert vci(float("nan"), 0.2, 0.6) is None


@pytest.mark.parametrize(
    ("value", "name"),
    [(5, "extreme"), (15, "severe"), (25, "moderate"), (35, "mild"), (40, "none"), (90, "none")],
)
def test_kogan_classes(value, name):
    assert drought_class(value) == name


def test_area_score_summarises_usable_pixels():
    out = score({"ndvi": [0.25, 0.3, 0.5], "ndvi_min": [0.2, 0.3, 0.2], "ndvi_max": [0.6, 0.3, 0.6]})
    assert out["pixels_used"] == 2 and out["class"] in {"mild", "moderate", "none", "severe"}
    empty = score({"ndvi": [0.3], "ndvi_min": [0.3], "ndvi_max": [0.3]})
    assert empty["class"] == "no data" and math.isnan(empty["vci_median"])
