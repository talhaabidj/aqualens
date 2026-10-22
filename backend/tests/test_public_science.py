"""The science the public pages state (frontend/lib/science.json) is the science the code runs.

The methodology page, the index explorer and the glossary render that file. Before it existed
the pages were typed by hand and kept the v1.0 NDWI formula, mask, mean and weights for weeks
after the code changed (QA doc 27, H4).
"""

from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.models.evidence import Odor, WaterColor
from app.models.risk_assessment import RiskLevel
from app.models.spectral_index import IndexName
from app.schemas.session import SessionCreate
from app.science import noaa, planner_calibration
from app.science.quality import CLOUDY
from app.services import confidence, hazard, indices, planner, risk_model
from app.services.satellite import planetary_provider

SCIENCE = json.loads(
    (Path(__file__).resolve().parents[2] / "frontend" / "lib" / "science.json").read_text()
)
BANDS = ("green", "red", "red_edge", "nir", "swir")
_OPS = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide}


def _evaluate(expr: str, stack: SimpleNamespace) -> np.ndarray:
    """A published formula over the bands: names, + - * / and brackets only."""

    def walk(node: ast.AST) -> np.ndarray:
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.Name) and node.id in BANDS:
            return getattr(stack, node.id)
        raise ValueError(f"not a band formula: {ast.dump(node)}")

    return walk(ast.parse(expr, mode="eval").body)


def _stack() -> SimpleNamespace:
    rng = np.random.default_rng(7)
    return SimpleNamespace(**{b: rng.uniform(0.005, 0.4, 500) for b in BANDS})


@pytest.mark.parametrize("entry", SCIENCE["indices"], ids=lambda e: e["key"])
def test_each_published_formula_is_the_one_computed(entry):
    stack = _stack()
    computed = indices._COMPUTERS[IndexName(entry["key"])](stack)
    np.testing.assert_allclose(_evaluate(entry["expr"], stack), computed, rtol=1e-12)


@pytest.mark.parametrize("entry", SCIENCE["indices"], ids=lambda e: e["key"])
def test_each_published_band_list_is_the_one_read(entry):
    used = [band.split(" ")[0] for band in indices._BAND_MAP[IndexName(entry["key"])]]
    assert entry["bands"] == used


def test_every_index_is_published_once():
    assert sorted(e["key"] for e in SCIENCE["indices"]) == sorted(n.value for n in IndexName)


def test_the_published_roles_are_what_the_score_uses():
    roles = {e["key"]: e["role"] for e in SCIENCE["indices"]}
    scored = {k for k, role in roles.items() if role == "scored"}
    assert scored == {"NDCI", "NDTI", "NDVI"}
    assert set(hazard.WEIGHTS) == {"ndci", "ndti", "ndvi_shore"}
    assert {k for k, role in roles.items() if role == "water"} == {"NDWI", "MNDWI"}


def test_the_water_test_and_its_minimum():
    stack = _stack()
    stack.valid_mask = np.ones(500, dtype=bool)
    test = SCIENCE["water_test"]
    expected = (indices.compute_ndwi(stack) > test["ndwi_above"]) & (
        indices.compute_mndwi(stack) > test["mndwi_above"]
    )
    np.testing.assert_array_equal(indices.water_mask(stack), expected)
    assert SCIENCE["min_water_pixels"] == indices.MIN_WATER_PIXELS


def test_cloud_classes_and_the_default_cloud_limit():
    assert SCIENCE["cloud_scl_classes"] == sorted(int(c) for c in CLOUDY)
    assert (
        SCIENCE["default_max_cloud_cover"] == SessionCreate.model_fields["max_cloud_cover"].default
    )


def test_the_chlorophyll_conversion_and_who_levels():
    published = SCIENCE["chlorophyll"]
    assert tuple(published["mishra_2012"]) == hazard.MISHRA_2012
    assert tuple(published["who_alert_levels_ug_l"]) == hazard.WHO_CHLA_BANDS_UG_L


def test_the_weights_and_ranges():
    code = {"ndci": "ndci", "ndti": "ndti", "ndvi": "ndvi_shore"}
    for key, name in code.items():
        assert SCIENCE["weights"][key] == pytest.approx(hazard.WEIGHTS[name], abs=5e-4)
        assert tuple(SCIENCE["ranges"][key]) == hazard.RANGES[name]


def test_the_level_edges_and_the_evidence_cap():
    levels = SCIENCE["levels"]
    below_medium, medium, high = (
        levels["medium_from"] - 1e-9,
        levels["medium_from"],
        levels["high_from"],
    )
    assert risk_model._bucket_level(below_medium) is RiskLevel.LOW
    assert risk_model._bucket_level(medium) is RiskLevel.MEDIUM
    assert risk_model._bucket_level(high - 1e-9) is RiskLevel.MEDIUM
    assert risk_model._bucket_level(high) is RiskLevel.HIGH
    alarm = SimpleNamespace(
        algae_present=True,
        water_color=WaterColor.RED,
        odor=Odor.ROTTEN,
        dead_fish_count=1000,
        complaints_count=1000,
        rainfall_mm=1000,
    )
    bonus, _ = risk_model._evidence_bonus([alarm])
    assert bonus == SCIENCE["evidence_bonus_max"]


def test_the_confidence_limits():
    published = SCIENCE["confidence"]
    assert published["cloud_share_above"] == confidence.CLOUD_FRACTION_MAX
    assert published["glint_swir_above"] == confidence.GLINT_SWIR_P50_MAX
    assert published["interval_width_above"] == confidence.CI_WIDTH_MAX


def test_the_lab_checked_accuracy_is_the_one_the_planner_uses():
    # The result page states how far lab samples land from a score; the sampling planner uses the
    # same measured figure (RMS over the NOAA match-ups before baseline 04.00).
    published = SCIENCE["confidence"]
    assert published["lab_rms_points"] == planner.SIGMA_DEFAULT
    assert f"{published['lab_rms_samples']} NOAA match-ups" in inspect.getsource(planner)


def test_the_published_lab_hit_rate_and_bias_are_measured():
    # "within 24 points on 64 % of samples, reads low": measured on the same match-ups, not
    # assumed from a normal error (Duo review of !153).
    pc = planner_calibration
    rows = [m for m in noaa.evaluate() if m.era == pc.LOOK_ERA]
    diff = pc.chlorophyll_points([m.ndci for m in rows]) - pc.chlorophyll_points(
        pc.ndci_for_chla(np.array([m.chla for m in rows]))
    )
    rms = float(np.sqrt(np.mean(diff * diff)))
    published = SCIENCE["confidence"]
    assert len(rows) == published["lab_rms_samples"]
    assert round(float(np.mean(np.abs(diff) <= rms)), 3) == published["lab_within_rms_share"]
    assert round(float(np.mean(diff)), 1) == published["lab_bias_points"]


def test_the_bands_read_and_the_area_of_the_minimum():
    assert SCIENCE["bands_read"] == sorted(planetary_provider.BAND_KEYS.values())
    # 10 m pixels: the 50-pixel minimum is the 0.5 ha the page and the API state.
    assert SCIENCE["pixel_area_m2"] == 10 * 10
    assert SCIENCE["min_water_pixels"] * SCIENCE["pixel_area_m2"] / 10_000 == 0.5


def test_the_top_of_the_chlorophyll_scale():
    assert SCIENCE["chlorophyll"]["top_of_scale_ug_l"] == hazard.CHLA_ANCHORS[0][-1]


def _observation(**counts: int) -> SimpleNamespace:
    base = {"dead_fish_count": 0, "complaints_count": 0, "algae_present": False}
    return SimpleNamespace(**{**base, **counts})


def test_the_urgency_thresholds():
    published = SCIENCE["urgency"]
    medium = RiskLevel.MEDIUM
    fish, complaints = published["dead_fish_at_least"], published["complaints_at_least"]
    routine = risk_model._bucket_urgency(medium, [_observation(dead_fish_count=fish - 1)])
    raised = risk_model._bucket_urgency(medium, [_observation(dead_fish_count=fish)])
    assert (routine.value, raised.value) == ("routine", "elevated")
    routine = risk_model._bucket_urgency(medium, [_observation(complaints_count=complaints - 1)])
    raised = risk_model._bucket_urgency(medium, [_observation(complaints_count=complaints)])
    assert (routine.value, raised.value) == ("routine", "elevated")


def test_the_interval_width():
    tail = (100 - SCIENCE["confidence"]["interval_percent"]) / 2
    expected = f"np.percentile(scores, [{tail:g}, {100 - tail:g}])"
    assert expected in inspect.getsource(confidence.hazard_interval)
