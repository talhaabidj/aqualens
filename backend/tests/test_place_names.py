"""Names for outlines picked on the map (app.services.place_names), with Nominatim stubbed."""

from __future__ import annotations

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
    monkeypatch.setattr(place_names, "_cache", {})
    return answers, calls


def _hit(name, category, kind, bbox, **address):
    return {
        "name": name,
        "category": category,
        "type": kind,
        "boundingbox": [str(v) for v in bbox],
        "address": address,
    }


def test_the_water_at_the_point_is_named(nominatim):
    answers, calls = nominatim
    answers["natural"] = _hit("Kalar Kahar Lake", "natural", "water", (32.77, 32.78, 72.70, 72.71))
    assert place_names.name_at(72.706, 32.776) == "Kalar Kahar Lake"
    assert [c.get("layer") for c in calls] == ["natural"]
    assert place_names.name_at(72.706, 32.776) == "Kalar Kahar Lake"  # cached
    assert len(calls) == 1


def test_water_far_from_the_point_names_the_place_instead(nominatim):
    answers, _ = nominatim
    # A river a few kilometres away is not the pond that was picked.
    answers["natural"] = _hit("Korang River", "waterway", "river", (33.75, 33.80, 73.15, 73.20))
    answers[None] = _hit(
        "G-9/2", "place", "suburb", (33.69, 33.71, 73.01, 73.03), suburb="G-9/2", city="Islamabad"
    )
    assert place_names.name_at(73.020, 33.700) == "Near G-9/2, Islamabad"


def test_land_features_are_not_water_names(nominatim):
    answers, _ = nominatim
    answers["natural"] = _hit("Margalla Hills", "natural", "ridge", (33.6, 33.8, 72.9, 73.2))
    answers[None] = _hit(
        "",
        "place",
        "village",
        (33.6, 33.8, 72.9, 73.2),
        village="Manakpur",
        county="Chakwal District",
    )
    assert place_names.name_at(73.0, 33.7) == "Near Manakpur, Chakwal District"


def test_a_failed_lookup_keeps_the_coordinates_and_is_tried_again(nominatim):
    answers, _ = nominatim
    answers["natural"] = httpx.ConnectTimeout("slow")
    assert place_names.name_at(73.125, 33.70) is None
    answers["natural"] = _hit("Rawal Lake", "natural", "water", (33.68, 33.72, 73.10, 73.15))
    assert place_names.name_at(73.125, 33.70) == "Rawal Lake"


def test_nothing_known_is_none(nominatim):
    assert place_names.name_at(0.0, 0.0) is None


def test_off_with_the_sample_provider(monkeypatch):
    called = []
    monkeypatch.setattr(place_names.httpx, "get", lambda *a, **k: called.append(1))
    assert place_names.enabled() is False  # the test settings use the sample provider
    assert place_names.name_at(73.0, 33.7) is None
    assert called == []


class _DB:
    def __init__(self):
        self.commits = 0

    def add(self, _):
        pass

    def commit(self):
        self.commits += 1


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
    monkeypatch.setattr(place_names, "name_at", lambda lon, lat: "Near G-9/2, Islamabad")
    wb = SimpleNamespace(name=name, centroid={"type": "Point", "coordinates": [73.02, 33.7]})
    db = _DB()
    pipeline._name_outline(db, wb)  # type: ignore[arg-type]
    assert (wb.name == "Near G-9/2, Islamabad") is renamed
    assert db.commits == int(renamed)
