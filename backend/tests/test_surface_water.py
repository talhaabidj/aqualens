"""Snap-to-water: synthetic geometry cases, a real JRC window (offline), and the API."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from affine import Affine
from fastapi.testclient import TestClient
from rasterio.transform import from_origin
from shapely.geometry import Point, shape

from app.main import app
from app.services import surface_water as sw

PIXEL = 0.00025  # JRC GSW pixel size in degrees (~28 m)
ORIGIN_LON, ORIGIN_LAT = 73.0, 33.8
TRANSFORM = from_origin(ORIGIN_LON, ORIGIN_LAT, PIXEL, PIXEL)
FIXTURE = Path(__file__).parent / "fixtures" / "jrc_gsw_rawal_occurrence.npz"


def _lonlat(row: float, col: float) -> tuple[float, float]:
    """Centre of pixel (row, col) in the synthetic grid."""
    return ORIGIN_LON + (col + 0.5) * PIXEL, ORIGIN_LAT - (row + 0.5) * PIXEL


def _disk(n: int, row: int, col: int, radius: int, value: int = 100) -> np.ndarray:
    yy, xx = np.mgrid[0:n, 0:n]
    occ = np.zeros((n, n), dtype=np.uint8)
    occ[(yy - row) ** 2 + (xx - col) ** 2 <= radius**2] = value
    return occ


def test_tap_on_water_returns_outline_containing_tap():
    occ = _disk(200, 100, 100, 40)
    lon, lat = _lonlat(100, 100)
    r = sw.snap_from_occurrence(occ, TRANSFORM, lon, lat)
    poly = shape(r.geometry)
    assert poly.covers(Point(lon, lat))
    assert r.distance_m == 0 and r.eroded and not r.clipped
    assert r.permanent_fraction == 1.0
    # Disk of radius 40 px eroded by one pixel: area within 10 % of pi * 39^2 pixels.
    px_m2 = (PIXEL * 110_574) * (PIXEL * 111_320 * np.cos(np.radians(lat)))
    assert r.area_km2 == pytest.approx(np.pi * 39**2 * px_m2 / 1e6, rel=0.1)


def test_tap_on_land_snaps_to_nearest_lake_within_distance():
    occ = _disk(200, 100, 60, 20)
    lon, lat = _lonlat(100, 95)  # ~15 px (~350 m) east of the eroded shore
    r = sw.snap_from_occurrence(occ, TRANSFORM, lon, lat)
    assert 250 < r.distance_m < 450


def test_tap_too_far_raises():
    occ = _disk(200, 100, 30, 10)
    lon, lat = _lonlat(100, 180)
    with pytest.raises(sw.NoSurfaceWaterError):
        sw.snap_from_occurrence(occ, TRANSFORM, lon, lat)


def test_small_pond_falls_back_to_uneroded_mask():
    occ = np.zeros((50, 50), dtype=np.uint8)
    occ[20:22, 20:22] = 100  # 2x2 px pond vanishes under 1 px erosion
    lon, lat = _lonlat(20.5, 20.5)
    r = sw.snap_from_occurrence(occ, TRANSFORM, lon, lat)
    assert not r.eroded and r.area_km2 > 0


def test_large_lake_is_clipped_to_square():
    occ = np.full((600, 600), 100, dtype=np.uint8)
    lon, lat = _lonlat(300, 300)
    r = sw.snap_from_occurrence(occ, TRANSFORM, lon, lat, sw.SnapParams(max_side_km=4))
    assert r.clipped
    assert r.area_km2 == pytest.approx(16.0, rel=0.05)


def test_threshold_nodata_and_islands():
    occ = _disk(200, 100, 100, 40, value=70)
    occ[95:106, 95:106] = 0  # island
    occ[0:5, :] = sw.NODATA
    lon, lat = _lonlat(100, 70)
    r = sw.snap_from_occurrence(occ, TRANSFORM, lon, lat)
    assert len(r.geometry["coordinates"]) == 2  # exterior + island hole
    assert r.permanent_fraction == 0.0  # 70 % occurrence is seasonal, not permanent
    with pytest.raises(sw.NoSurfaceWaterError):
        sw.snap_from_occurrence(occ, TRANSFORM, lon, lat, sw.SnapParams(threshold=80))


def test_intersects_tile_parses_all_hemispheres():
    assert sw._intersects_tile("70E_40Nv1_3_2020", (73.0, 33.0, 74.0, 34.0))
    assert not sw._intersects_tile("80E_40Nv1_3_2020", (73.0, 33.0, 74.0, 34.0))
    assert sw._intersects_tile("90W_50Nv1_3_2020", (-83.3, 41.7, -83.2, 41.8))
    assert sw._intersects_tile("80W_0Nv1_3_2020", (-75.0, -5.0, -74.0, -4.0))
    assert not sw._intersects_tile("80W_10Sv1_3_2020", (-75.0, -5.0, -74.0, -4.0))


def test_window_bounds_cover_square_and_search_distance():
    p = sw.SnapParams(max_side_km=6, max_distance_m=1000)
    _minx, miny, _maxx, maxy = sw.window_bounds(73.125, 33.7, p)
    assert (maxy - miny) * 110_574 == pytest.approx(8_000, rel=1e-6)


def test_real_rawal_lake_window_offline():
    """JRC GSW occurrence around Rawal Lake (Islamabad), as read from Planetary Computer."""
    data = np.load(FIXTURE)
    r = sw.snap_from_occurrence(
        data["occurrence"], Affine(*data["transform"]), 73.125, 33.70, sw.SnapParams()
    )
    assert r.area_km2 == pytest.approx(4.63, abs=0.05)
    assert 0.5 < r.permanent_fraction < 0.65  # reservoir level varies seasonally
    assert len(r.geometry["coordinates"]) >= 2  # islands kept as holes
    assert not r.clipped


def test_api_snap_ok_and_not_found(monkeypatch):
    data = np.load(FIXTURE)
    real = sw.snap_from_occurrence(data["occurrence"], Affine(*data["transform"]), 73.125, 33.70)

    def fake_snap(lon, lat, params):
        if lon > 0:
            return real
        raise sw.NoSurfaceWaterError("no surface water within 1000 m")

    monkeypatch.setattr(sw, "snap", fake_snap)
    client = TestClient(app)
    ok = client.get("/api/v1/surface-water/snap", params={"lon": 73.125, "lat": 33.7})
    assert ok.status_code == 200 and ok.headers["cache-control"].startswith("public")
    body = ok.json()
    assert body["geometry"]["type"] == "Polygon" and body["area_km2"] == real.area_km2
    assert "JRC Global Surface Water" in body["attribution"]
    assert body["name"] is None  # no OpenStreetMap lookups with the sample provider
    missing = client.get("/api/v1/surface-water/snap", params={"lon": -10, "lat": 10})
    assert missing.status_code == 404
    bad = client.get("/api/v1/surface-water/snap", params={"lon": 0, "lat": 85})
    assert bad.status_code == 422


def test_api_snap_names_the_water_from_a_point_inside_it(monkeypatch):
    from shapely.geometry import Point, shape

    from app.services import place_names

    data = np.load(FIXTURE)
    real = sw.snap_from_occurrence(data["occurrence"], Affine(*data["transform"]), 73.125, 33.70)
    monkeypatch.setattr(sw, "snap", lambda lon, lat, params: real)
    asked: list[tuple[float, float]] = []

    def fake_name(lon, lat):
        asked.append((lon, lat))
        return "Rawal Lake"

    monkeypatch.setattr(place_names, "name_at", fake_name)
    body = (
        TestClient(app)
        .get("/api/v1/surface-water/snap", params={"lon": 73.125, "lat": 33.7})
        .json()
    )
    assert body["name"] == "Rawal Lake"
    assert shape(real.geometry).contains(Point(asked[0]))


def test_an_unnamed_snap_is_cached_briefly_so_a_later_lookup_can_name_it(monkeypatch):
    from app.services import place_names

    data = np.load(FIXTURE)
    real = sw.snap_from_occurrence(data["occurrence"], Affine(*data["transform"]), 73.125, 33.70)
    monkeypatch.setattr(sw, "snap", lambda lon, lat, params: real)
    monkeypatch.setattr(place_names, "enabled", lambda: True)
    monkeypatch.setattr(place_names, "name_at", lambda lon, lat: None)  # Nominatim failed
    r = TestClient(app).get("/api/v1/surface-water/snap", params={"lon": 73.125, "lat": 33.7})
    assert r.json()["name"] is None
    assert r.headers["cache-control"] == "public, max-age=300"
