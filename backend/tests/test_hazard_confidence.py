"""The water-quality hazard (app.services.hazard) and confidence (app.services.confidence)."""

from __future__ import annotations

import numpy as np
import pytest

from app.models.risk_assessment import RiskLevel
from app.models.spectral_index import IndexName
from app.services import confidence, hazard
from app.services.indices import MIN_WATER_PIXELS, IndexAggregate, compute_all
from app.services.risk_model import score_risk
from app.services.satellite.base import BandStack


def _ndci_for(chla: float) -> float:
    a, b, c = hazard.MISHRA_2012
    return (-b + np.sqrt(b * b - 4 * c * (a - chla))) / (2 * c)


@pytest.mark.parametrize(
    ("chla", "level"),
    [
        (8.0, RiskLevel.LOW),
        (12.5, RiskLevel.MEDIUM),
        (23.0, RiskLevel.MEDIUM),
        (25.0, RiskLevel.HIGH),
    ],
)
def test_who_alert_levels_set_the_risk_level(chla, level):
    """12 µg/L (WHO alert level 1) starts medium, 24 µg/L (level 2) starts high."""
    ndci = _ndci_for(chla)
    agg = [IndexAggregate(IndexName.NDCI, ndci, ndci, ndci, 0.0, 100, "", [])]
    assert score_risk(agg).level is level


def test_turbidity_can_raise_the_hazard_but_never_lower_it():
    clear = hazard.hazard(_ndci_for(13.0), -0.3, 0.0)
    turbid = hazard.hazard(_ndci_for(13.0), 0.6, 0.6)
    assert clear == pytest.approx(float(hazard.who_chlorophyll(_ndci_for(13.0))))
    assert turbid > clear


def test_an_uncertain_view_of_clean_water_adds_no_hazard():
    """S7: the old 'weak water signal' penalties made clean water read as risk."""
    assert hazard.hazard(-0.25, -0.3, -0.1) == 0.0  # NDCI below the Mishra minimum: no chlorophyll


def test_missing_indices_contribute_nothing_and_never_saturate():
    nan = float("nan")
    assert hazard.hazard(nan, nan, nan) == 0.0
    assert score_risk([]).score == 0.0


def test_hazard_is_vectorised_and_equals_the_scalar_form():
    ndci = np.array([-0.2, 0.0, 0.1, 0.4])
    ndti = np.array([-0.3, 0.1, 0.3, 0.5])
    ndvi = np.array([0.0, 0.1, 0.2, 0.5])
    vec = hazard.hazard(ndci, ndti, ndvi)
    assert vec == pytest.approx([hazard.hazard(*v) for v in zip(ndci, ndti, ndvi, strict=True)])


def _water(
    n: int = 40, *, swir: float = 0.005, ndci_noise: float = 0.0, seed: int = 0
) -> BandStack:
    rng = np.random.default_rng(seed)
    shape = (n, n)
    red = np.full(shape, 0.03, np.float32)
    red_edge = (red * (1 + 0.1 + ndci_noise * rng.standard_normal(shape))).astype(np.float32)
    return BandStack(
        blue=np.full(shape, 0.05, np.float32),
        green=np.full(shape, 0.06, np.float32),
        red=red,
        red_edge=red_edge,
        nir=np.full(shape, 0.01, np.float32),
        swir=np.full(shape, swir, np.float32),
        valid_mask=np.ones(shape, bool),
        aoi_pixels=n * n,
    )


def test_clear_open_water_is_high_confidence_with_a_chlorophyll_estimate():
    stack = _water()
    report = confidence.assess(stack, compute_all(stack))
    assert report.level == "high" and report.reasons == []
    assert report.chla_ug_l is not None and report.chla_ug_l > 4
    lo, hi = report.hazard_ci
    assert lo <= hi


def test_too_little_water_is_insufficient_not_a_score():
    stack = _water(6)  # 36 pixels < 50
    assert MIN_WATER_PIXELS > 36
    report = confidence.assess(stack, compute_all(stack))
    assert report.insufficient and report.hazard_ci is None and "36" in report.reasons[0]


def test_glint_and_cloud_each_lower_confidence_one_step():
    glint = _water(swir=0.045)
    assert confidence.assess(glint, compute_all(glint)).level == "medium"
    both = _water(swir=0.045)
    both.cloud_pixels, both.aoi_pixels = 900, 2500
    report = confidence.assess(both, compute_all(both))
    assert report.level == "low" and len(report.reasons) == 2


def test_the_interval_is_deterministic_and_wider_for_patchy_water():
    calm, patchy = _water(), _water(ndci_noise=0.8, seed=3)
    a = confidence.assess(patchy, compute_all(patchy)).hazard_ci
    b = confidence.assess(patchy, compute_all(patchy)).hazard_ci
    calm_ci = confidence.assess(calm, compute_all(calm)).hazard_ci
    assert a == b
    assert a[1] - a[0] > calm_ci[1] - calm_ci[0]


def test_confidence_serialises_for_the_session_record():
    stack = _water()
    d = confidence.assess(stack, compute_all(stack)).as_dict()
    assert d["level"] == "high" and isinstance(d["hazard_ci"], list)
