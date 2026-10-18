"""Properties the science must have for every input, not only the examples (hypothesis)."""

from __future__ import annotations

import numpy as np
from affine import Affine
from hypothesis import given, settings
from hypothesis import strategies as st

from app.models.evidence import FieldEvidence
from app.models.spectral_index import IndexName
from app.science.scene import Grid
from app.services import hazard
from app.services.indices import IndexAggregate, compute_all, water_mask
from app.services.risk_model import score_risk
from app.services.satellite.base import BandStack
from app.services.satellite.planetary_provider import align_to_grid
from tests.test_science_foundation import UTM17

index = st.floats(min_value=-1.0, max_value=1.0, allow_nan=False)
reflectance = st.floats(min_value=0.001, max_value=0.6, allow_nan=False)


@given(index, index, index)
def test_hazard_is_always_between_0_and_1(ndci, ndti, ndvi):
    assert 0.0 <= hazard.hazard(ndci, ndti, ndvi) <= 1.0


@given(index, index, index, st.floats(min_value=0.0, max_value=0.5))
def test_more_chlorophyll_turbidity_or_biomass_never_lowers_the_hazard(ndci, ndti, ndvi, step):
    base = hazard.hazard(ndci, ndti, ndvi)
    assert hazard.hazard(min(ndci + step, 1.0), ndti, ndvi) >= base - 1e-12
    assert hazard.hazard(ndci, min(ndti + step, 1.0), ndvi) >= base - 1e-12
    assert hazard.hazard(ndci, ndti, min(ndvi + step, 1.0)) >= base - 1e-12


@given(index, index, index, st.integers(min_value=0, max_value=20))
def test_field_evidence_can_only_raise_the_score(ndci, ndti, ndvi, dead_fish):
    aggs = [
        IndexAggregate(name, v, v, v, 0.0, 100, "", [])
        for name, v in (
            (IndexName.NDCI, ndci),
            (IndexName.NDTI, ndti),
            (IndexName.NDVI, ndvi),
        )
    ]
    evidence = FieldEvidence(session_id=None, dead_fish_count=dead_fish, algae_present=True)
    assert score_risk(aggs, [evidence]).score >= score_risk(aggs).score


@settings(max_examples=40, deadline=None)
@given(
    st.lists(reflectance, min_size=6, max_size=6),
    st.floats(min_value=0.1, max_value=1.6),
)
def test_ratio_indices_do_not_depend_on_overall_brightness(bands, gain):
    """Normalised differences are invariant to a common gain (illumination, a calibration factor)."""

    def stack(scale):
        arrays = [np.full((8, 8), b * scale, np.float32) for b in bands]
        return BandStack(*arrays, valid_mask=np.ones((8, 8), bool))

    a, b = compute_all(stack(1.0)), compute_all(stack(gain))
    assert np.array_equal(water_mask(stack(1.0)), water_mask(stack(gain)))
    for x, y in zip(a.aggregates, b.aggregates, strict=True):
        if x.name is not IndexName.WRI:  # WRI is a ratio of sums: also invariant
            assert abs(x.value - y.value) < 1e-4


@settings(max_examples=40, deadline=None)
@given(st.integers(min_value=1, max_value=30), st.integers(min_value=1, max_value=30))
def test_a_20m_grid_with_the_same_origin_aligns_as_an_exact_2x_replication(rows, cols):
    src = Grid((rows, cols), Affine(20, 0, 500_000, 0, -20, 4_600_000), UTM17)
    dst = Grid((2 * rows, 2 * cols), Affine(10, 0, 500_000, 0, -10, 4_600_000), UTM17)
    arr = np.arange(rows * cols, dtype=np.int32).reshape(rows, cols)
    expected = np.repeat(np.repeat(arr, 2, axis=0), 2, axis=1)
    assert np.array_equal(align_to_grid(arr, src, dst, -1), expected)


def test_mad_and_effective_n_describe_spread_and_independent_evidence():
    """Informative statistics beside each median (never part of the score)."""
    import numpy as np

    from app.services.indices import IndexName, aggregate_index, effective_n

    rng = np.random.default_rng(1)
    noise = rng.normal(0.0, 1.0, size=(40, 40))
    smooth = np.cumsum(np.cumsum(noise, axis=0), axis=1)  # strongly correlated neighbours
    mask = np.ones_like(noise, dtype=bool)
    assert effective_n(noise, mask) > 1200  # nearly independent: close to n = 1600
    assert effective_n(smooth, mask) < 100  # neighbours repeat each other
    agg = aggregate_index(IndexName.NDCI, np.full((5, 5), 0.2), np.ones((5, 5), dtype=bool))
    assert agg.mad == 0.0 and agg.n_effective == 25  # no variation: every pixel counts
    values = np.array([[0.0, 1.0, 2.0, 3.0, 100.0]])
    agg = aggregate_index(IndexName.NDCI, values, np.ones_like(values, dtype=bool))
    assert agg.value == 2.0 and agg.mad == 1.0  # an outlier barely moves the MAD


def test_effective_n_by_blocks_matches_the_direct_correlation():
    """The running-sum, blocked computation gives the textbook pairwise correlation."""
    import numpy as np

    from app.services.indices import effective_n

    rng = np.random.default_rng(7)
    field = np.cumsum(rng.normal(size=(300, 120)), axis=1).astype(np.float32)
    valid = rng.random(field.shape) > 0.2
    h = valid[:, :-1] & valid[:, 1:]
    v = valid[:-1, :] & valid[1:, :]
    a = np.concatenate([field[:, :-1][h], field[:-1, :][v]]).astype(np.float64)
    b = np.concatenate([field[:, 1:][h], field[1:, :][v]]).astype(np.float64)
    rho = min(max(float(np.corrcoef(a, b)[0, 1]), 0.0), 0.99)
    expected = max(1, round(int(valid.sum()) * (1 - rho) / (1 + rho)))
    for block in (7, 64, 256, 1000):  # block edges must neither drop nor double-count pairs
        assert effective_n(field, valid, block_rows=block) == expected


def test_effective_n_of_a_flat_field_is_n_whatever_its_level():
    """No rounding noise may pass for correlation: a constant field carries n independent values."""
    import numpy as np

    from app.services.indices import effective_n

    for level in (0.2, -0.73, 1234.5678):
        field = np.full((60, 60), level, dtype=np.float32)
        assert effective_n(field, np.ones_like(field, dtype=bool)) == 3600
