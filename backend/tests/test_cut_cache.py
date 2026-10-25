"""The content-addressed scene cut cache: a repeat assessment reads no imagery."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from app.services.satellite import planetary_provider as pp
from app.services.satellite.base import NoClearViewError


def cut(item_id: str, kb: int = 4):
    dn = {"B03": np.zeros(kb * 512, dtype=np.uint16)}  # kb KiB
    return SimpleNamespace(item_id=item_id, dn=dn, meta={"provider_bytes": kb * 1024 + 16_384})


AOI = {
    "type": "Polygon",
    "coordinates": [[[9.2, 45.9], [9.3, 45.9], [9.3, 46.0], [9.2, 45.9]]],
}


def test_the_same_scene_and_area_are_read_once(monkeypatch):
    reads = []
    monkeypatch.setattr(
        pp, "read_cut", lambda item, geometry: reads.append(item.id) or cut(item.id)
    )
    monkeypatch.setattr(pp, "bandstack_from_cut", lambda c: ("stack", c.item_id))
    provider = pp.PlanetaryComputerProvider("https://stac.invalid")
    item = SimpleNamespace(id="S2B_MSIL2A_20251001_R022_T32TNR_20251001")
    # The first read reports what the provider's files cost; the cached one reports nothing read.
    assert provider._read_bands_cached(item, AOI) == (
        ("stack", item.id),
        4 * 1024 + 16_384,
    )
    assert provider._read_bands_cached(item, AOI) == (("stack", item.id), 0)
    assert reads == [item.id]
    other_area = {
        **AOI,
        "coordinates": [[[9.0, 45.0], [9.1, 45.0], [9.1, 45.1], [9.0, 45.0]]],
    }
    provider._read_bands_cached(item, other_area)
    assert reads == [item.id, item.id]
    assert (provider._cuts.hits, provider._cuts.misses) == (1, 2)


def test_a_cloudy_scene_is_not_read_again_to_be_skipped_again(monkeypatch):
    reads = []

    def cloudy(item, geometry):
        reads.append(item.id)
        error = NoClearViewError("no clear pixel")
        error.provider_bytes = 2_200 + 16_384  # the SCL window and its header were read
        raise error

    monkeypatch.setattr(pp, "read_cut", cloudy)
    provider = pp.PlanetaryComputerProvider("https://stac.invalid")
    item = SimpleNamespace(id="cloudy")
    costs = []
    for _ in range(2):
        with pytest.raises(NoClearViewError) as raised:
            provider._read_bands_cached(item, AOI)
        costs.append(raised.value.provider_bytes)
    assert reads == ["cloudy"]
    # The refusal cost its SCL read once; the cached refusal costs nothing.
    assert costs == [2_200 + 16_384, 0]


def test_a_scene_refused_after_a_full_read_still_reports_its_bytes(monkeypatch):
    monkeypatch.setattr(pp, "read_cut", lambda item, geometry: cut(item.id, 8))

    def no_clear_pixel(c):
        raise NoClearViewError("no clear pixel after masking")

    monkeypatch.setattr(pp, "bandstack_from_cut", no_clear_pixel)
    provider = pp.PlanetaryComputerProvider("https://stac.invalid")
    with pytest.raises(NoClearViewError) as raised:
        provider._read_bands_cached(SimpleNamespace(id="masked"), AOI)
    assert raised.value.provider_bytes == 8 * 1024 + 16_384


def test_least_recently_used_cuts_go_first_and_oversize_cuts_are_not_kept():
    cache = pp.CutCache(max_bytes=10 * 1024)
    cache.put("a", cut("a", 4))
    cache.put("b", cut("b", 4))
    assert cache.get("a") is not None  # a is now the most recent
    cache.put("c", cut("c", 4))  # 12 KiB > 10 KiB: b goes
    assert cache.get("b") is None and cache.get("a") is not None and cache.get("c") is not None
    cache.put("huge", cut("huge", 64))
    assert cache.get("huge") is None


def test_the_key_depends_on_the_item_and_the_exact_area():
    assert pp.CutCache.key("x", AOI) == pp.CutCache.key("x", dict(reversed(list(AOI.items()))))
    assert pp.CutCache.key("x", AOI) != pp.CutCache.key("y", AOI)


def test_cached_cloudy_answers_are_fresh_exceptions_without_the_scene(monkeypatch):
    big = np.zeros(10_000)

    def cloudy(item, geometry):
        scene = big  # noqa: F841 - kept alive by the live exception's traceback
        raise NoClearViewError("no clear pixel")

    monkeypatch.setattr(pp, "read_cut", cloudy)
    provider = pp.PlanetaryComputerProvider("https://stac.invalid")
    item = SimpleNamespace(id="cloudy")
    with pytest.raises(NoClearViewError):
        provider._read_bands_cached(item, AOI)
    stored = provider._cuts.get(pp.CutCache.key("cloudy", AOI))
    assert isinstance(stored, NoClearViewError) and stored.__traceback__ is None
    errors = []
    for _ in range(2):
        with pytest.raises(NoClearViewError) as caught:
            provider._read_bands_cached(item, AOI)
        errors.append(caught.value)
    assert errors[0] is not errors[1] and errors[0] is not stored
