"""Tests for spectral index band math."""

from __future__ import annotations

import numpy as np
import pytest

from app.models.spectral_index import IndexName
from app.services.indices import (
    aggregate_index,
    compute_all,
    compute_mndwi,
    compute_ndci,
    compute_ndti,
    compute_ndvi,
    compute_ndwi,
    compute_wri,
    scoring_mask,
    water_mask,
)
from app.services.satellite.base import BandStack


def _stack(**overrides) -> BandStack:
    # Derive the target shape from the first overridden band array so that
    # callers can pass small (1×2 / 2×2) fixtures without having to also
    # supply a matching ``valid`` mask. Defaults to 4×4 when none is given.
    shape: tuple[int, ...] = (4, 4)
    for key in ("blue", "green", "red", "red_edge", "nir", "swir"):
        arr = overrides.get(key)
        if isinstance(arr, np.ndarray):
            shape = arr.shape
            break
    base = np.full(shape, 0.1, dtype=np.float32)
    blue = overrides.get("blue", base)
    green = overrides.get("green", base)
    red = overrides.get("red", base)
    red_edge = overrides.get("red_edge", base)
    nir = overrides.get("nir", base)
    swir = overrides.get("swir", base)
    valid = overrides.get("valid", np.ones(shape, dtype=bool))
    return BandStack(
        blue=blue,
        green=green,
        red=red,
        red_edge=red_edge,
        nir=nir,
        swir=swir,
        valid_mask=valid,
    )


def test_ndwi_water_is_positive():
    """McFeeters NDWI: water reflects more green than near infrared."""
    stack = _stack(
        green=np.full((4, 4), 0.4, dtype=np.float32), nir=np.full((4, 4), 0.1, dtype=np.float32)
    )
    arr = compute_ndwi(stack)
    # NDWI = (0.4-0.1)/(0.4+0.1) = 0.6
    assert np.allclose(arr, 0.6, atol=1e-6)


def test_ndwi_does_not_depend_on_swir():
    """Issue #4: the old NIR/SWIR form flipped sign on noise over clear water (NIR ≈ SWIR ≈ 0.007)."""
    green, nir = np.full((2, 2), 0.05, np.float32), np.full((2, 2), 0.007, np.float32)
    a = compute_ndwi(_stack(green=green, nir=nir, swir=np.full((2, 2), 0.006, np.float32)))
    b = compute_ndwi(_stack(green=green, nir=nir, swir=np.full((2, 2), 0.008, np.float32)))
    assert np.array_equal(a, b) and np.all(a > 0)


def test_mndwi_uses_green_minus_swir():
    stack = _stack(
        green=np.full((4, 4), 0.3, dtype=np.float32), swir=np.full((4, 4), 0.1, dtype=np.float32)
    )
    arr = compute_mndwi(stack)
    assert np.allclose(arr, 0.5, atol=1e-6)


def test_ndti_red_over_green():
    stack = _stack(
        red=np.full((4, 4), 0.25, dtype=np.float32), green=np.full((4, 4), 0.15, dtype=np.float32)
    )
    arr = compute_ndti(stack)
    assert np.allclose(arr, 0.25, atol=1e-6)


def test_ndci_red_edge_minus_red():
    stack = _stack(
        red_edge=np.full((4, 4), 0.18, dtype=np.float32),
        red=np.full((4, 4), 0.10, dtype=np.float32),
    )
    arr = compute_ndci(stack)
    # (0.18 - 0.10) / (0.18 + 0.10) = 0.2857
    assert np.allclose(arr, 0.08 / 0.28, atol=1e-6)


def test_ndvi_nir_minus_red():
    stack = _stack(
        nir=np.full((4, 4), 0.6, dtype=np.float32), red=np.full((4, 4), 0.1, dtype=np.float32)
    )
    arr = compute_ndvi(stack)
    assert np.allclose(arr, 0.5 / 0.7, atol=1e-6)


def test_wri_strong_water_signal():
    stack = _stack(
        green=np.full((4, 4), 0.2, dtype=np.float32),
        red=np.full((4, 4), 0.15, dtype=np.float32),
        nir=np.full((4, 4), 0.05, dtype=np.float32),
        swir=np.full((4, 4), 0.05, dtype=np.float32),
    )
    arr = compute_wri(stack)
    assert np.all(arr >= 2.5)


def test_safe_div_produces_nan_for_zero_denominator():
    stack = _stack(green=np.zeros((2, 2), dtype=np.float32), nir=np.zeros((2, 2), dtype=np.float32))
    arr = compute_ndwi(stack)
    assert np.all(np.isnan(arr))


def test_water_mask_requires_both_ndwi_and_mndwi_positive():
    # Pixel A: water (Green > NIR, Green > SWIR) → both indices positive.
    # Pixel B: dry land (Green < NIR, Green < SWIR) → both negative.
    nir = np.array([[0.05, 0.4]], dtype=np.float32)
    swir = np.array([[0.05, 0.4]], dtype=np.float32)
    green = np.array([[0.3, 0.05]], dtype=np.float32)
    stack = _stack(nir=nir, swir=swir, green=green)
    mask = water_mask(stack)
    assert mask[0, 0]
    assert not mask[0, 1]


def test_water_mask_rejects_vegetation():
    # Vegetation reflects strongly in NIR: NDWI and MNDWI are both negative.
    stack = _stack(
        nir=np.full((2, 2), 0.40, np.float32),
        swir=np.full((2, 2), 0.20, np.float32),
        green=np.full((2, 2), 0.10, np.float32),
    )
    assert not water_mask(stack).any()


def test_water_mask_rejects_bright_surfaces_that_fool_mndwi():
    # Built-up or bright soil: Green > SWIR (MNDWI > 0, a false positive alone) but NIR > Green.
    stack = _stack(
        green=np.full((2, 2), 0.20, np.float32),
        nir=np.full((2, 2), 0.25, np.float32),
        swir=np.full((2, 2), 0.15, np.float32),
    )
    assert np.all(compute_mndwi(stack) > 0)
    assert not water_mask(stack).any()


def test_scoring_mask_drops_water_touching_land_but_not_the_window_edge():
    """S4: shore pixels mix land into the signal; open water at the window edge does not."""
    shape = (12, 12)
    green = np.full(shape, 0.06, np.float32)
    nir = np.full(shape, 0.01, np.float32)
    swir = np.full(shape, 0.005, np.float32)
    nir[:, 9:], swir[:, 9:], green[:, 9:] = 0.3, 0.25, 0.08  # land on the right
    stack = _stack(green=green, nir=nir, swir=swir)
    scored, shoreline_only = scoring_mask(stack)
    assert not shoreline_only
    assert scored[:, :8].all()  # open water, including the window edge at column 0
    assert not scored[:, 8].any()  # touches land
    assert not scored[:, 9:].any()  # land


def test_scoring_mask_keeps_a_narrow_river_and_says_so():
    shape = (40, 40)
    green = np.full(shape, 0.08, np.float32)
    nir = np.full(shape, 0.3, np.float32)
    swir = np.full(shape, 0.25, np.float32)
    green[:, 19:21], nir[:, 19:21], swir[:, 19:21] = 0.06, 0.01, 0.005  # a 2-pixel river
    scored, shoreline_only = scoring_mask(_stack(green=green, nir=nir, swir=swir))
    assert shoreline_only and int(scored.sum()) == 80


def test_aggregate_is_the_median_so_a_few_glinting_pixels_do_not_move_it():
    arr = np.full((10, 10), 0.1, np.float32)
    arr[0, :5] = 0.9  # 5 % outliers
    agg = aggregate_index(IndexName.NDCI, arr, np.ones_like(arr, dtype=bool))
    assert agg.value == pytest.approx(0.1)


def test_aggregate_index_returns_masked_mean():
    stack = _stack(
        nir=np.full((4, 4), 0.5, dtype=np.float32), swir=np.full((4, 4), 0.1, dtype=np.float32)
    )
    arr = compute_ndwi(stack)
    mask = np.ones_like(arr, dtype=bool)
    agg = aggregate_index(IndexName.NDWI, arr, mask)
    assert agg.name is IndexName.NDWI
    assert agg.sample_count == 16
    assert agg.interpretation


def test_compute_all_returns_six_indices():
    stack = _stack(
        nir=np.full((4, 4), 0.4, dtype=np.float32),
        swir=np.full((4, 4), 0.1, dtype=np.float32),
        red_edge=np.full((4, 4), 0.2, dtype=np.float32),
    )
    bundle = compute_all(stack)
    names = {agg.name for agg in bundle.aggregates}
    assert names == set(IndexName)
    assert 0.0 <= bundle.water_fraction <= 1.0


def test_compute_all_reports_water_fraction_for_water():
    # An obviously-water scene (green above NIR and SWIR everywhere).
    stack = _stack(
        green=np.full((4, 4), 0.30, dtype=np.float32),
        nir=np.full((4, 4), 0.05, dtype=np.float32),
        swir=np.full((4, 4), 0.05, dtype=np.float32),
    )
    bundle = compute_all(stack)
    assert bundle.water_fraction == 1.0


def test_compute_all_reports_water_fraction_for_land():
    # Land-dominated scene (NIR and SWIR above green → both indices negative everywhere).
    stack = _stack(
        green=np.full((4, 4), 0.05, dtype=np.float32),
        nir=np.full((4, 4), 0.30, dtype=np.float32),
        swir=np.full((4, 4), 0.30, dtype=np.float32),
    )
    bundle = compute_all(stack)
    assert bundle.water_fraction == 0.0


def _dark_lake(nir_zero_share: float) -> BandStack:
    """30x30 of clear water (green 0.05, red 0.02, NIR 0.01); a share of it reads NIR 0."""
    shape = (30, 30)
    nir = np.full(shape, 0.01, dtype=np.float32)
    nir.ravel()[: int(nir.size * nir_zero_share)] = 0.0  # under the BOA offset, clipped to 0
    return _stack(
        green=np.full(shape, 0.05, dtype=np.float32),
        red=np.full(shape, 0.02, dtype=np.float32),
        red_edge=np.full(shape, 0.02, dtype=np.float32),
        nir=nir,
        swir=np.full(shape, 0.005, dtype=np.float32),
    )


def test_a_clipped_band_does_not_set_an_index_median():
    """Science 1.2.0 (QA doc 27, H5): NIR 0 makes NDVI exactly -1 and NDWI exactly +1."""
    bundle = compute_all(_dark_lake(0.7))
    by_name = {a.name: a for a in bundle.aggregates}
    expected_ndvi = (0.01 - 0.02) / (0.01 + 0.02)
    assert by_name[IndexName.NDVI].value == pytest.approx(expected_ndvi, abs=1e-6)
    assert by_name[IndexName.NDWI].value < 1.0
    assert by_name[IndexName.NDVI].sample_count == 900 - 630
    assert bundle.water_pixels == 900  # dark water is still water: the test uses every pixel


def test_an_index_with_no_measurable_pixel_over_water_is_unknown_not_land():
    bundle = compute_all(_dark_lake(1.0))
    ndvi = next(a for a in bundle.aggregates if a.name is IndexName.NDVI)
    assert np.isnan(ndvi.value) and ndvi.sample_count == 0
    ndti = next(a for a in bundle.aggregates if a.name is IndexName.NDTI)
    assert ndti.sample_count == bundle.scored_pixels  # unaffected: red and green read above 0


def test_an_unmeasurable_index_says_so_and_is_stored_and_served_as_null(client, sample_polygon):
    from sqlmodel import Session

    from app.core.database import get_engine
    from app.services.pipeline import store_indices
    from tests.test_pipeline import _seed_session, _seed_water_body

    bundle = compute_all(_dark_lake(1.0))
    ndvi = next(a for a in bundle.aggregates if a.name is IndexName.NDVI)
    assert ndvi.interpretation == "not measurable over this water"
    with Session(get_engine()) as db:
        sess = _seed_session(db, _seed_water_body(db, sample_polygon))
        store_indices(db, sess, bundle.aggregates)
        session_id = sess.id
    served = client.get(f"/api/v1/sessions/{session_id}/indices")
    assert served.status_code == 200  # null, not a bare NaN the JSON encoder refuses
    by_name = {i["name"]: i for i in served.json()}
    assert by_name["NDVI"]["value"] is None and by_name["NDTI"]["value"] is not None
