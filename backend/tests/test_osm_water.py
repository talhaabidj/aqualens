"""OpenStreetMap water outlines, the second source for a tapped lake (Nominatim stubbed)."""

from __future__ import annotations

from collections import OrderedDict

import httpx
import pytest
from shapely.geometry import Point, Polygon, shape

from app.services import osm_water
from app.services import surface_water as sw


def _ring(west: float, south: float, east: float, north: float) -> list[dict[str, float]]:
    return [
        {"lon": west, "lat": south},
        {"lon": east, "lat": south},
        {"lon": east, "lat": north},
        {"lon": west, "lat": north},
        {"lon": west, "lat": south},
    ]


# A pond of about 330 m x 330 m around (73.0, 33.0).
POND = _ring(72.998, 32.9985, 73.0015, 33.0015)


def _pond() -> Polygon:
    return Polygon([(p["lon"], p["lat"]) for p in POND])


def _hit(category: str, kind: str, geojson: dict) -> dict:
    return {"category": category, "type": kind, "osm_type": "way", "osm_id": 7, "geojson": geojson}


@pytest.mark.parametrize(
    ("hit", "found"),
    [
        (
            _hit(
                "water",
                "lake",
                {"type": "Polygon", "coordinates": [[[p["lon"], p["lat"]] for p in POND]]},
            ),
            1,
        ),
        (
            _hit(
                "natural",
                "water",
                {"type": "Polygon", "coordinates": [[[p["lon"], p["lat"]] for p in POND]]},
            ),
            1,
        ),
        (
            _hit(
                "waterway",
                "river",
                {"type": "LineString", "coordinates": [[73.0, 33.0], [73.1, 33.1]]},
            ),
            0,
        ),
        (
            _hit(
                "natural",
                "wood",
                {"type": "Polygon", "coordinates": [[[p["lon"], p["lat"]] for p in POND]]},
            ),
            0,
        ),
        (None, 0),
    ],
)
def test_only_a_water_area_is_an_outline(monkeypatch, hit, found):
    monkeypatch.setattr(osm_water.place_names, "reverse_natural", lambda lon, lat, **k: hit)
    areas = osm_water.water_areas(73.0, 33.0)
    assert len(areas) == found
    if found:
        assert areas[0][1] == "way/7" and areas[0][0].covers(Point(73.0, 33.0))


def test_a_tap_on_an_osm_pond_snaps_to_it_set_back_from_the_shore():
    pond = _pond()
    result = sw.snap_from_polygons([(pond, "way/7")], 73.0, 33.0)
    assert result.source == "osm" and result.source_items == ("osm:way/7",)
    assert result.distance_m == 0 and result.eroded
    assert result.permanent_fraction is None and result.threshold is None
    assert "OpenStreetMap" in result.attribution
    outline = shape(result.geometry)
    assert pond.contains(outline) and outline.area < pond.area
    assert 0.08 < result.area_km2 < 0.12


def test_no_osm_water_nearby_is_no_surface_water():
    far = _pond()
    with pytest.raises(sw.NoSurfaceWaterError):
        sw.snap_from_polygons([(far, "way/8")], 73.05, 33.05)


def _result(source: str, distance_m: float) -> sw.SnapResult:
    return sw.SnapResult(
        geometry={"type": "Polygon", "coordinates": []},
        area_km2=1.0,
        permanent_fraction=None if source == "osm" else 0.9,
        distance_m=distance_m,
        clipped=False,
        eroded=True,
        threshold=None if source == "osm" else 50,
        source_items=(),
        source=source,
    )


@pytest.fixture
def sources(monkeypatch):
    """Stub both sources: set ``jrc`` / ``osm`` to a SnapResult, None (nothing) or an exception."""
    state: dict[str, object] = {"jrc": None, "osm": None, "osm_calls": 0}

    def fake_jrc(lon, lat, params):
        if state["jrc"] is None:
            raise sw.NoSurfaceWaterError("no JRC water")
        return state["jrc"]

    def fake_osm(polygons, lon, lat, params):
        state["osm_calls"] = int(state["osm_calls"]) + 1  # type: ignore[call-overload]
        if isinstance(state["osm"], Exception):
            raise state["osm"]
        if state["osm"] is None:
            raise sw.NoSurfaceWaterError("no OSM water")
        return state["osm"]

    monkeypatch.setattr(sw, "_snap_cached", fake_jrc)
    monkeypatch.setattr(osm_water, "enabled", lambda: True)
    monkeypatch.setattr(osm_water, "water_areas", lambda *a: [])
    monkeypatch.setattr(sw, "snap_from_polygons", fake_osm)
    monkeypatch.setattr(sw, "_osm_cache", OrderedDict())
    return state


def test_a_tap_on_jrc_water_never_asks_openstreetmap(sources):
    sources["jrc"] = _result("jrc_gsw", 0)
    assert sw.snap(73.0, 33.0).source == "jrc_gsw"
    assert sources["osm_calls"] == 0


def test_openstreetmap_outlines_water_jrc_does_not_have(sources):
    sources["osm"] = _result("osm", 0)
    assert sw.snap(73.0, 33.0).source == "osm"


def test_the_closer_of_the_two_wins(sources):
    sources["jrc"] = _result("jrc_gsw", 800)  # older water a field away
    sources["osm"] = _result("osm", 0)  # the reservoir under the tap, filled after 2020
    assert sw.snap(73.0, 33.0).source == "osm"
    sources["jrc"], sources["osm"] = _result("jrc_gsw", 100), _result("osm", 400)
    assert sw.snap(73.1, 33.1).source == "jrc_gsw"


def test_nothing_from_either_source_is_no_surface_water(sources):
    with pytest.raises(sw.NoSurfaceWaterError):
        sw.snap(73.0, 33.0)


def test_an_openstreetmap_failure_falls_back_to_jrc_and_is_tried_again(sources):
    sources["jrc"] = _result("jrc_gsw", 300)
    sources["osm"] = httpx.ConnectTimeout("busy")
    assert sw.snap(73.0, 33.0).source == "jrc_gsw"
    sources["osm"] = _result("osm", 0)
    assert sw.snap(73.0, 33.0).source == "osm"  # the failure was not cached


def test_off_with_the_sample_provider():
    assert osm_water.enabled() is False
