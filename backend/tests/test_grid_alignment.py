"""Transform-based alignment of the 20 m Sentinel-2 bands onto the 10 m grid (issue #5).

B05, B11 and the SCL are cropped with their own window, so their origin can differ from the 10 m
window by 10 m. Each 10 m pixel must take the 20 m cell that contains its centre. These tests use
synthetic grids with known offsets, so they assert the geometry offline; the effect on the real
scenes is measured by the Earth Truth job.
"""

from __future__ import annotations

import numpy as np
import pytest
from affine import Affine
from rasterio.crs import CRS
from rasterio.warp import transform_geom

from app.science.earth_truth import evaluate_site
from app.science.quality import SCL
from app.science.scene import Grid
from app.services.indices import water_mask
from app.services.satellite.base import SatelliteError
from app.services.satellite.planetary_provider import align_to_grid, bandstack_from_cut
from tests.test_science_foundation import UTM17, _site, _synthetic_cut

X0, Y0 = 566_000.0, 4_639_000.0


def _grid(shape: tuple[int, int], res: float, dx: float = 0.0, dy: float = 0.0) -> Grid:
    """A north-up grid of ``res`` m pixels whose origin is (X0 + dx, Y0 + dy)."""
    return Grid(shape=shape, transform=Affine(res, 0, X0 + dx, 0, -res, Y0 + dy), crs=UTM17)


def _reference(arr: np.ndarray, src: Grid, dst: Grid, fill) -> np.ndarray:
    """Slow per-pixel version: the source cell that contains each destination pixel centre."""
    out = np.full(dst.shape, fill, dtype=arr.dtype)
    for i in range(dst.shape[0]):
        for j in range(dst.shape[1]):
            x, y = dst.transform * (j + 0.5, i + 0.5)
            col, row = ~src.transform * (x, y)
            r, c = int(np.floor(row)), int(np.floor(col))
            if 0 <= r < src.shape[0] and 0 <= c < src.shape[1]:
                out[i, j] = arr[r, c]
    return out


# ------------------------------------------------------------------ align_to_grid
@pytest.mark.parametrize("shape", [(3, 5), (4, 4), (7, 9)])
def test_equal_origins_give_an_exact_2x_replication(shape):
    """Includes odd shapes and the first/last row, where np.linspace repeated 3 and 1 times."""
    arr = np.arange(shape[0] * shape[1], dtype=np.uint16).reshape(shape)
    out = align_to_grid(arr, _grid(shape, 20), _grid((2 * shape[0], 2 * shape[1]), 10), fill=0)
    np.testing.assert_array_equal(out, np.repeat(np.repeat(arr, 2, axis=0), 2, axis=1))


def test_offset_origin_by_hand():
    """20 m window 10 m east of the 10 m window: 10 m column 0 has no cell, then 0, 0, 1."""
    src = np.array([[1, 2], [3, 4]], dtype=np.uint16)
    out = align_to_grid(src, _grid((2, 2), 20, dx=10), _grid((4, 4), 10), fill=99)
    expected = [[99, 1, 1, 2], [99, 1, 1, 2], [99, 3, 3, 4], [99, 3, 3, 4]]
    np.testing.assert_array_equal(out, np.array(expected, dtype=np.uint16))


@pytest.mark.parametrize(
    "dx, dy", [(10, 0), (-10, 0), (0, 10), (0, -10), (10, -10), (-10, 10), (20, 20)]
)
def test_each_pixel_takes_the_cell_containing_its_centre(dx, dy):
    rng = np.random.default_rng(0)
    arr = rng.integers(1, 1000, size=(7, 9)).astype(np.uint16)
    src, dst = _grid((7, 9), 20, dx, dy), _grid((13, 17), 10)
    out = align_to_grid(arr, src, dst, fill=0)
    np.testing.assert_array_equal(out, _reference(arr, src, dst, 0))


@pytest.mark.parametrize("dtype, fill", [(np.bool_, True), (np.uint16, 0), (np.float32, np.nan)])
def test_pixels_without_a_source_cell_get_fill_and_dtype_is_kept(dtype, fill):
    arr = (np.arange(16).reshape(4, 4) % 3 + 1).astype(dtype)
    east = align_to_grid(arr, _grid((4, 4), 20, dx=10), _grid((8, 8), 10), fill=fill)
    west = align_to_grid(arr, _grid((4, 4), 20, dx=-10), _grid((8, 8), 10), fill=fill)
    assert east.dtype == west.dtype == arr.dtype
    edge = np.full(8, fill, dtype=dtype)
    np.testing.assert_array_equal(east[:, 0], edge)  # window starts 10 m east
    np.testing.assert_array_equal(west[:, -1], edge)  # window ends 10 m short


def test_a_different_crs_is_refused():
    other = Grid(shape=(2, 2), transform=_grid((2, 2), 20).transform, crs=CRS.from_epsg(32618))
    with pytest.raises(SatelliteError, match="CRS"):
        align_to_grid(np.zeros((2, 2), np.uint16), other, _grid((4, 4), 10), fill=0)


def test_a_rotated_grid_is_refused():
    rotated = Grid(shape=(2, 2), transform=Affine(20, 0.5, X0, 0, -20, Y0), crs=UTM17)
    with pytest.raises(SatelliteError, match="rotated"):
        align_to_grid(np.zeros((2, 2), np.uint16), rotated, _grid((4, 4), 10), fill=0)
    with pytest.raises(SatelliteError, match="rotated"):
        align_to_grid(np.zeros((4, 4), np.uint16), _grid((4, 4), 10), rotated, fill=0)


def test_an_array_that_does_not_match_its_grid_is_refused():
    with pytest.raises(SatelliteError, match="shape"):
        align_to_grid(np.zeros((3, 3), np.uint16), _grid((2, 2), 20), _grid((4, 4), 10), fill=0)


# ------------------------------------------------------------------ bandstack_from_cut
def _shifted_cut(dx: float, dy: float):
    """Open-water cut whose B05, B11 and SCL windows start (dx, dy) m from the 10 m window.

    The AOI is wider than every window, so only the grid geometry decides which pixels are valid.
    """
    cut = _synthetic_cut()
    ring = [
        [X0 - 200, Y0 + 200],
        [X0 + 600, Y0 + 200],
        [X0 + 600, Y0 - 600],
        [X0 - 200, Y0 - 600],
        [X0 - 200, Y0 + 200],
    ]
    cut.geometry = transform_geom(UTM17, "EPSG:4326", {"type": "Polygon", "coordinates": [ring]})
    for key in ("B05", "B11", "SCL"):
        g = cut.grids[key]
        t = g.transform
        shifted = Affine(t.a, 0, t.c + dx, 0, t.e, t.f + dy)
        cut.grids[key] = Grid(shape=g.shape, transform=shifted, crs=g.crs)
    return cut


def test_a_20m_step_edge_moves_the_water_boundary_with_the_grid_origin():
    """B11 is water on its left 10 columns and land on its right 10, window 10 m east.

    10 m columns 1..20 pair with water cells, 21..39 with land, and column 0 has no 20 m cell.
    Pairing by array position (the old behaviour) kept column 0 and put the boundary elsewhere.
    """
    cut = _shifted_cut(10.0, 0.0)
    cut.dn["B11"][:, 10:] = 2500  # SWIR 0.25: land, fails NDWI and MNDWI
    stack = bandstack_from_cut(cut)
    expected = np.zeros((40, 40), dtype=bool)
    expected[:, 1:21] = True
    np.testing.assert_array_equal(water_mask(stack), expected)
    assert not stack.valid_mask[:, 0].any()
    assert stack.valid_mask[:, 1:].all()


def test_a_window_10m_north_leaves_the_last_row_without_a_20m_cell():
    cut = _shifted_cut(0.0, 10.0)
    cut.dn["B11"][:] = (100 + np.arange(20, dtype=np.uint16))[:, None]  # DN encodes the 20 m row
    stack = bandstack_from_cut(cut)
    assert stack.valid_mask[:-1].all() and not stack.valid_mask[-1].any()
    row_20m = (np.arange(39) * 10 + 15) // 20  # floor((10 i + 5 + 10) / 20)
    np.testing.assert_allclose(stack.swir[:-1, 5], (100 + row_20m) / 10_000.0, rtol=1e-6)


@pytest.mark.parametrize("dx, dy", [(10.0, 0.0), (0.0, 10.0), (10.0, 10.0)])
def test_scl_and_b11_pick_the_same_20m_cell(dx, dy):
    clear = bandstack_from_cut(_shifted_cut(dx, dy))
    cut = _shifted_cut(dx, dy)
    cut.dn["SCL"][4, 7] = int(SCL.CLOUD_HIGH)
    stack = bandstack_from_cut(cut)
    marker = np.zeros(cut.dn["B11"].shape, dtype=bool)
    marker[4, 7] = True
    expected = align_to_grid(marker, cut.grids["B11"], cut.target_grid, fill=False)
    assert int(expected.sum()) == 4  # an interior 20 m cell covers 2 x 2 pixels of 10 m
    assert np.array_equal(clear.valid_mask & ~stack.valid_mask, expected)


# ------------------------------------------------------------------ harness
def test_harness_cloud_check_uses_the_production_alignment():
    """The verifier must mask the same 10 m pixels as production, or it cannot see a shifted edge."""
    cut = _shifted_cut(10.0, 0.0)
    cut.dn["SCL"][4, 7] = int(SCL.CLOUD_HIGH)
    result = evaluate_site(_site(), cut)
    cloud = {r.name: r for r in result.invariants}["cloud_pixels_scored"]
    assert cloud.passed, cloud
