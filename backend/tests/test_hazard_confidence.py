"""The water-quality hazard (app.services.hazard) and confidence (app.services.confidence)."""

from __future__ import annotations

import numpy as np
import pytest

from app.models.risk_assessment import RiskLevel
from app.models.spectral_index import IndexName
from app.science import invariants as inv
from app.services import confidence, hazard
from app.services.indices import MIN_WATER_PIXELS, IndexAggregate, compute_all, water_mask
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


def _bright_nir_water(nir: float, n: int = 40) -> BandStack:
    """Open water whose near-infrared reads ``nir`` everywhere (clear water is about 0.01)."""
    stack = _water(n)
    stack.nir = np.full(stack.nir.shape, nir, np.float32)
    return stack


@pytest.mark.parametrize(
    ("nir", "reasons", "level"),
    [(0.029, 0, "high"), (0.031, 1, "medium")],
)
def test_water_bright_in_near_infrared_lowers_confidence_one_step(nir, reasons, level):
    """The 10th percentile of NIR over the water above the Earth Truth limit is one reason."""
    stack = _bright_nir_water(nir)
    report = confidence.assess(stack, compute_all(stack))
    assert len(report.reasons) == reasons and report.level == level
    assert all("near-infrared" in r for r in report.reasons)


def test_the_near_infrared_reason_is_plain_language_for_the_public_page():
    stack = _bright_nir_water(0.05)
    [reason] = confidence.assess(stack, compute_all(stack)).reasons
    assert "bright in near-infrared" in reason and "haze, sun glint or sediment" in reason
    assert "chlorophyll estimate is less reliable" in reason
    assert "0.050" in reason and str(inv.DARK_NIR_P10_MAX) in reason


def test_the_limit_is_the_earth_truth_constant_not_a_copy(monkeypatch):
    stack = _bright_nir_water(0.05)
    monkeypatch.setattr(inv, "DARK_NIR_P10_MAX", 0.06)
    assert confidence.assess(stack, compute_all(stack)).reasons == []


def test_bright_near_infrared_adds_to_the_glint_reason():
    """Glint lifts both bands: the SWIR reason and the NIR reason are two, so the level is low."""
    stack = _bright_nir_water(0.05)
    stack.swir = np.full(stack.swir.shape, 0.045, np.float32)
    report = confidence.assess(stack, compute_all(stack))
    assert report.level == "low" and len(report.reasons) == 2


def test_too_few_water_pixels_leave_the_near_infrared_check_out():
    stack = _bright_nir_water(0.05, n=6)  # 36 water pixels < 50: insufficient, as before
    report = confidence.assess(stack, compute_all(stack))
    assert report.insufficient and len(report.reasons) == 1
    assert "near-infrared" not in report.reasons[0]


@pytest.mark.parametrize(("floor", "fails"), [(0.0, False), (0.02, False), (0.035, True)])
def test_the_reason_follows_the_earth_truth_check_on_the_water_pixels(floor, fails):
    """A noisy NIR field: the reason appears exactly when dark_water_nir_p10 fails on water_mask."""
    stack = _water()
    rng = np.random.default_rng(7)
    stack.nir = (floor + rng.uniform(0.0, 0.02, stack.nir.shape)).astype(np.float32)
    check = inv.dark_water_nir(stack.nir, water_mask(stack))
    report = confidence.assess(stack, compute_all(stack))
    has = any("near-infrared" in r for r in report.reasons)
    assert (not check.passed) is fails and has is fails
