"""Cloud, cloud shadow and thin cirrus (Sentinel-2 SCL classes 3, 8, 9, 10) must not be scored.

Issue #3: on erie_partly_cloudy_2025 most pixels that pass the NDWI and MNDWI water test are SCL
cloud. These tests use synthetic scenes (all open water, SCL = water) with a known SCL block, so
they assert the mechanics offline; the real-scene effect is measured by the Earth Truth job.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.warp import transform_geom

from app.science import noaa
from app.science.quality import CLOUDY, SCL
from app.services.indices import compute_all, water_mask
from app.services.satellite import planetary_provider as pp
from app.services.satellite.base import NoClearViewError, SceneNotFoundError
from app.services.satellite.planetary_provider import (
    BAND_KEYS,
    align_to_grid,
    bandstack_from_cut,
    read_cut,
)
from tests.test_science_foundation import UTM17, _synthetic_cut

BANDS = ("blue", "green", "red", "red_edge", "nir", "swir")


def _on_10m(cut, mask_20m):
    """A 20 m boolean mask on the 10 m target grid, aligned from the SCL grid by the transforms."""
    return align_to_grid(mask_20m, cut.grids["SCL"], cut.target_grid, fill=False)


def _cut(scl_class: SCL | None = None):
    """Open-water synthetic cut with SCL = water; a 4x4 block (20 m pixels) set to ``scl_class``."""
    cut = _synthetic_cut()
    cut.dn["SCL"][:] = int(SCL.WATER)
    if scl_class is not None:
        cut.dn["SCL"][2:6, 2:6] = int(scl_class)
    return cut


def test_scl_class_numbers_match_sen2cor_and_the_noaa_constants():
    assert [int(c) for c in CLOUDY] == [3, 8, 9, 10]
    assert int(SCL.WATER) == 6
    assert noaa.CLOUDY_CLASSES == (3, 8, 9, 10)
    assert noaa.WATER_CLASS == 6


@pytest.mark.parametrize("cls", CLOUDY)
def test_cloud_classes_are_nan_in_every_band_and_invalid(cls):
    clear = bandstack_from_cut(_cut())
    cut = _cut(cls)
    stack = bandstack_from_cut(cut)
    cloud = _on_10m(cut, cut.dn["SCL"] == int(cls))
    assert cloud.any() and clear.valid_mask[cloud].all()
    assert np.array_equal(stack.valid_mask, clear.valid_mask & ~cloud)
    for band in BANDS:
        arr = getattr(stack, band)
        assert np.isnan(arr[cloud]).all(), band
        np.testing.assert_array_equal(arr[~cloud], getattr(clear, band)[~cloud])


def test_cloud_pixels_leave_the_water_mask_and_the_aggregates():
    clear = bandstack_from_cut(_cut())
    cut = _cut(SCL.CLOUD_HIGH)
    stack = bandstack_from_cut(cut)
    cloud = _on_10m(cut, cut.dn["SCL"] == int(SCL.CLOUD_HIGH))
    assert water_mask(clear)[cloud].all()  # the cloud block looks like water to NDWI and MNDWI
    assert not water_mask(stack)[cloud].any()
    bundle, clear_bundle = compute_all(stack), compute_all(clear)
    expected = int(water_mask(clear).sum()) - int(cloud.sum())
    assert {a.sample_count for a in bundle.aggregates} == {expected}
    assert bundle.water_fraction == pytest.approx(clear_bundle.water_fraction)


def test_all_cloud_scene_is_refused_not_scored():
    """No clear pixel: refuse the scene. Scoring it would aggregate NaN, and the risk model clamps
    NaN to the top of every range (a fully clouded lake scored 0.75, high, before this guard)."""
    cut = _cut()
    cut.dn["SCL"][:] = int(SCL.CLOUD_MEDIUM)
    with pytest.raises(NoClearViewError, match="no clear pixel"):
        bandstack_from_cut(cut)


def test_fetch_skips_a_scene_clouded_over_the_aoi_and_takes_the_next(monkeypatch):
    clouded, clear = _cut(), _cut()
    clouded.dn["SCL"][:] = int(SCL.CLOUD_HIGH)
    items = [_item("newest-clouded", clouded), _item("older-clear", clear)]
    provider = _provider(monkeypatch, items)
    bundle = provider.fetch(
        geometry=clear.geometry, start_date=date(2025, 7, 1), end_date=date(2025, 7, 31),
        max_cloud_cover=40.0,
    )  # fmt: skip
    assert bundle.scene_id == "older-clear"
    assert bundle.bands.valid_mask.any()


def test_fetch_fails_clearly_when_every_scene_is_clouded_over_the_aoi(monkeypatch):
    clouded = _cut()
    clouded.dn["SCL"][:] = int(SCL.THIN_CIRRUS)
    provider = _provider(monkeypatch, [_item("a", clouded), _item("b", clouded)])
    with pytest.raises(SceneNotFoundError, match="2 checked"):
        provider.fetch(
            geometry=clouded.geometry, start_date=date(2025, 7, 1), end_date=date(2025, 7, 31),
            max_cloud_cover=40.0,
        )  # fmt: skip


def test_read_cut_refuses_a_clouded_aoi_after_reading_only_the_scl(tmp_path, monkeypatch):
    item, geometry = _geotiff_item(tmp_path, scl_value=int(SCL.CLOUD_MEDIUM))
    opened = []
    real_open = rasterio.open

    def spy(path, *args, **kwargs):
        opened.append(Path(path).stem)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(pp.rasterio, "open", spy)
    with pytest.raises(NoClearViewError, match="no clear pixel"):
        read_cut(item, geometry)
    assert opened == ["SCL"]


def _item(item_id: str, cut):
    return SimpleNamespace(
        id=item_id, cut=cut, datetime=datetime(2025, 7, 15, tzinfo=UTC), assets={},
        properties={"eo:cloud_cover": 20.0, "datetime": "2025-07-15T16:00:00Z"},
    )  # fmt: skip


def _provider(monkeypatch, items):
    """A provider whose STAC search returns ``items`` and whose band read converts each item's cut."""
    search = SimpleNamespace(items=lambda: iter(items))
    provider = pp.PlanetaryComputerProvider("https://stac.invalid")
    monkeypatch.setattr(
        provider, "_client_lazy", lambda: SimpleNamespace(search=lambda **_: search)
    )
    monkeypatch.setattr(pp.planetary_computer, "sign", lambda item: item)
    monkeypatch.setattr(pp, "_read_bands", lambda item, geometry: bandstack_from_cut(item.cut))
    return provider


@pytest.mark.parametrize("row, col", [(0, 0), (10, 10), (9, 3), (19, 19)])
def test_scl_is_resampled_exactly_like_the_20m_reflectance_bands(row, col):
    """The cloud mask lands on the same 10 m pixels that take B05/B11 from that 20 m pixel.

    Both use :func:`align_to_grid` (issue #5), so the mask is consistent with the bands it
    removes. Here the B11 grid, not the SCL, gives the expected 10 m pixels.
    """
    clear = bandstack_from_cut(_cut())
    cut = _cut()
    cut.dn["SCL"][row, col] = int(SCL.CLOUD_HIGH)
    stack = bandstack_from_cut(cut)
    marker = np.zeros(cut.dn["B11"].shape, dtype=bool)
    marker[row, col] = True
    expected = align_to_grid(marker, cut.grids["B11"], cut.target_grid, fill=False)
    assert expected.any()
    assert np.array_equal(clear.valid_mask & ~stack.valid_mask, expected)


@pytest.mark.parametrize("cls", [c for c in SCL if c not in CLOUDY])
def test_other_scl_classes_leave_the_output_unchanged(cls):
    base = bandstack_from_cut(_cut())
    cut = _cut()
    cut.dn["SCL"][:] = int(cls)
    stack = bandstack_from_cut(cut)
    assert np.array_equal(stack.valid_mask, base.valid_mask)
    for band in BANDS:
        np.testing.assert_array_equal(getattr(stack, band), getattr(base, band))


def test_cut_without_scl_warns_and_behaves_as_before(caplog):
    base = bandstack_from_cut(_cut())
    cut = _cut()
    del cut.dn["SCL"], cut.grids["SCL"]
    with caplog.at_level(logging.WARNING):
        stack = bandstack_from_cut(cut)
    assert any("SCL" in r.getMessage() for r in caplog.records if r.levelno == logging.WARNING)
    assert np.array_equal(stack.valid_mask, base.valid_mask)
    for band in BANDS:
        np.testing.assert_array_equal(getattr(stack, band), getattr(base, band))


def _geotiff_item(tmp_path, *, scl_value: int = int(SCL.WATER)):
    """A tiny scene of one-value GeoTIFFs (every band and the SCL) and an AOI inside it."""
    x0, y0 = 566_000.0, 4_639_000.0
    transform = Affine(10.0, 0, x0, 0, -10.0, y0)
    assets = {}
    for key in (*BAND_KEYS.values(), "SCL"):
        path = tmp_path / f"{key}.tif"
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            height=20,
            width=20,
            count=1,
            dtype="uint16",
            crs=UTM17,
            transform=transform,
        ) as dst:
            dst.write(np.full((20, 20), scl_value if key == "SCL" else 700, dtype=np.uint16), 1)
        assets[key] = SimpleNamespace(href=str(path))
    ring = [
        [x0 + 50, y0 - 50],
        [x0 + 150, y0 - 50],
        [x0 + 150, y0 - 150],
        [x0 + 50, y0 - 150],
        [x0 + 50, y0 - 50],
    ]
    geometry = transform_geom(UTM17, "EPSG:4326", {"type": "Polygon", "coordinates": [ring]})
    return SimpleNamespace(id="synthetic", properties={}, assets=assets), geometry


def test_read_cut_reads_scl_and_keeps_it_out_of_the_reflectance_bands(tmp_path):
    item, geometry = _geotiff_item(tmp_path)
    cut = read_cut(item, geometry)
    assert "SCL" not in BAND_KEYS.values()
    assert set(cut.dn) == {*BAND_KEYS.values(), "SCL"}
    assert set(cut.grids) == set(cut.dn)


def test_stac_searches_are_cached_for_an_hour_and_signed_afresh(monkeypatch):
    clear = _cut()
    calls = []
    provider = _provider(monkeypatch, [_item("only", clear)])
    real_client = provider._client_lazy

    def counting_client():
        client = real_client()
        return SimpleNamespace(search=lambda **kw: calls.append(kw) or client.search(**kw))

    monkeypatch.setattr(provider, "_client_lazy", counting_client)
    args = {
        "geometry": clear.geometry,
        "start_date": date(2025, 7, 1),
        "end_date": date(2025, 7, 31),
    }
    provider.fetch(max_cloud_cover=40.0, **args)
    provider.fetch(max_cloud_cover=40.0, **args)
    assert len(calls) == 1  # the second assessment of the same lake reuses the search
    provider.fetch(max_cloud_cover=20.0, **args)
    assert len(calls) == 2  # a different query searches again
    now = pp.time.monotonic()
    monkeypatch.setattr(pp.time, "monotonic", lambda: now + pp.SEARCH_TTL_S + 1)
    provider.fetch(max_cloud_cover=40.0, **args)
    assert len(calls) == 3  # stale after an hour
