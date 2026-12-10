"""Names for outlines picked on the map (app.services.place_names), with Nominatim stubbed."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any

import httpx
import pytest

from app.services import place_names


@pytest.fixture
def nominatim(monkeypatch):
    """Answer reverse lookups from a table keyed by layer; record every request."""
    answers: dict[str | None, Any] = {}
    calls: list[dict[str, str]] = []

    def fake_get(url, *, params, headers, timeout):
        calls.append(params)
        assert headers["User-Agent"].startswith("AquaLens/")
        answer = answers.get(params.get("layer"))
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(
            200, json=answer or {"error": "Unable to geocode"}, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(place_names.httpx, "get", fake_get)
    monkeypatch.setattr(place_names, "enabled", lambda: True)
    monkeypatch.setattr(place_names, "MIN_INTERVAL_S", 0.0)
    monkeypatch.setattr(place_names, "_cache", OrderedDict())
    monkeypatch.setattr(place_names, "_hits", OrderedDict())
    return answers, calls


def _square(lon: float, lat: float, half: float) -> dict[str, Any]:
    ring = [
        [lon - half, lat - half],
        [lon + half, lat - half],
        [lon + half, lat + half],
        [lon - half, lat + half],
        [lon - half, lat - half],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


def _hit(name, category, kind, geojson=None, **address):
    return {
        "name": name,
        "category": category,
        "type": kind,
        "geojson": geojson,
        "address": address,
    }


def test_the_water_at_the_point_is_named(nominatim):
    answers, calls = nominatim
    answers["natural"] = _hit(
        "Kalar Kahar Lake", "natural", "water", _square(72.706, 32.776, 0.005)
    )
    assert place_names.name_at(72.706, 32.776) == "Kalar Kahar Lake"
    assert [c.get("layer") for c in calls] == ["natural"]
    assert calls[0]["polygon_geojson"] == "1"  # the outline: for the distance, and for osm_water
    assert place_names.name_at(72.706, 32.776) == "Kalar Kahar Lake"  # cached
    assert len(calls) == 1


def test_a_long_river_whose_box_holds_the_point_but_runs_far_from_it_is_not_its_name(nominatim):
    answers, _ = nominatim
    # A diagonal river: its bounding box covers the pond, the line itself passes ~3 km away.
    river = {"type": "LineString", "coordinates": [[73.00, 33.65], [73.10, 33.75]]}
    answers["natural"] = _hit("Korang River", "waterway", "river", river)
    answers[None] = _hit("G-9/2", "place", "suburb", suburb="G-9/2", city="Islamabad")
    assert place_names.name_at(73.020, 33.700) == "Near G-9/2, Islamabad"


def test_a_river_beside_the_point_is_its_name(nominatim):
    answers, _ = nominatim
    river = {"type": "LineString", "coordinates": [[73.0, 33.699], [73.04, 33.699]]}  # ~110 m
    answers["natural"] = _hit("Lai Nadi", "waterway", "stream", river)
    assert place_names.name_at(73.020, 33.700) == "Lai Nadi"


def test_land_features_are_not_water_names(nominatim):
    answers, _ = nominatim
    answers["natural"] = _hit("Margalla Hills", "natural", "ridge", _square(73.0, 33.7, 0.1))
    answers[None] = _hit("", "place", "village", village="Manakpur", county="Chakwal District")
    assert place_names.name_at(73.0, 33.7) == "Near Manakpur, Chakwal District"


def test_a_failed_lookup_keeps_the_coordinates_and_is_tried_again(nominatim):
    answers, _ = nominatim
    answers["natural"] = httpx.ConnectTimeout("slow")
    assert place_names.name_at(73.125, 33.70) is None
    answers["natural"] = _hit("Rawal Lake", "natural", "water", _square(73.125, 33.70, 0.02))
    assert place_names.name_at(73.125, 33.70) == "Rawal Lake"


def test_nothing_known_is_none_and_is_not_asked_again(nominatim):
    _, calls = nominatim
    assert place_names.name_at(0.0, 0.0) is None
    asked = len(calls)
    assert place_names.name_at(0.0, 0.0) is None
    assert len(calls) == asked


def test_a_tap_does_not_wait_long_for_its_turn(nominatim):
    held, release = threading.Event(), threading.Event()

    def hold():
        with place_names._lock:
            held.set()
            release.wait(5)

    holder = threading.Thread(target=hold)
    holder.start()
    held.wait(5)
    started = time.monotonic()
    try:
        assert place_names.name_at(73.0, 33.7, wait_s=0.2) is None  # skipped, like a failure
    finally:
        release.set()
        holder.join()
    assert time.monotonic() - started < 2
    assert place_names._cache == {}  # tried again next time


def test_the_natural_lookup_is_shared_with_the_outline(nominatim):
    answers, calls = nominatim
    answers["natural"] = _hit(
        "Kalar Kahar Lake", "natural", "water", _square(72.706, 32.776, 0.005)
    )
    place_names.name_at(72.706, 32.776)
    hit = place_names.reverse_natural(
        72.706, 32.776, polygon_threshold=place_names.OUTLINE_THRESHOLD_DEG
    )
    assert hit is not None and hit["geojson"]["type"] == "Polygon"
    assert len(calls) == 1


def test_off_with_the_sample_provider(monkeypatch):
    called = []
    monkeypatch.setattr(place_names.httpx, "get", lambda *a, **k: called.append(1))
    assert place_names.enabled() is False  # the test settings use the sample provider
    assert place_names.name_at(73.0, 33.7) is None
    assert called == []


class _DB:
    def __init__(self, fail: bool = False):
        self.commits = 0
        self.rollbacks = 0
        self.fail = fail

    def add(self, _):
        pass

    def commit(self):
        if self.fail:
            raise RuntimeError("water body deleted mid-run")
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


@pytest.mark.parametrize(
    ("name", "renamed"),
    [
        ("33.700°N · 73.020°E", True),
        ("33.7, 73.02", True),
        ("My pond", False),
        ("Rawal Lake", False),
    ],
)
def test_a_run_names_only_an_outline_named_by_its_coordinates(monkeypatch, name, renamed):
    from types import SimpleNamespace

    from app.services import pipeline

    monkeypatch.setattr(place_names, "enabled", lambda: True)
    monkeypatch.setattr(place_names, "name_at", lambda lon, lat, **k: "Near G-9/2, Islamabad")
    wb = SimpleNamespace(name=name, centroid={"type": "Point", "coordinates": [73.02, 33.7]})
    db = _DB()
    pipeline._name_outline(db, wb)  # type: ignore[arg-type]
    assert (wb.name == "Near G-9/2, Islamabad") is renamed
    assert db.commits == int(renamed)


def test_naming_never_fails_the_run(monkeypatch):
    from types import SimpleNamespace

    from app.services import pipeline

    monkeypatch.setattr(place_names, "enabled", lambda: True)
    monkeypatch.setattr(place_names, "name_at", lambda lon, lat, **k: "Near G-9/2, Islamabad")
    wb = SimpleNamespace(
        id="wb", name="33.7, 73.02", centroid={"type": "Point", "coordinates": [73.02, 33.7]}
    )
    db = _DB(fail=True)
    pipeline._name_outline(db, wb)  # type: ignore[arg-type]
    assert db.rollbacks == 1


def test_the_caches_keep_only_the_newest_answers():
    cache: OrderedDict[int, str] = OrderedDict()
    for key in range(5):
        place_names.remember(cache, key, str(key), 3)
    assert list(cache) == [2, 3, 4]
