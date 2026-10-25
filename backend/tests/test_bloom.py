"""Where the algae is: the bloom extent and its map, from the same pixels as the score."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

from app.science import invariants as inv
from app.services import bloom, hazard
from app.services.satellite.base import BandStack


def _ndci_for(chla: float) -> float:
    """The NDCI whose chlorophyll estimate is ``chla`` (bisection on the monotone branch)."""
    lo, hi = -0.2, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if hazard.chla_ug_l(mid) < chla:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


LOW, MID, HIGH = _ndci_for(5.0), _ndci_for(15.0), _ndci_for(30.0)


def _stack(ndci_rows: list[list[float]], bounds=None) -> tuple[BandStack, np.ndarray]:
    """A stack whose NDCI equals the given values over a scored mask of ones (red fixed at 0.05)."""
    ndci = np.asarray(ndci_rows, dtype=float)
    red = np.full(ndci.shape, 0.05)
    red_edge = red * (1 + ndci) / (1 - ndci)  # NDCI = (re - red) / (re + red)
    ones = np.ones(ndci.shape, dtype=bool)
    stack = BandStack(
        blue=red,
        green=red,
        red=red,
        red_edge=red_edge,
        nir=red * 0.2,
        swir=red * 0.2,
        valid_mask=ones,
        bounds_lonlat=bounds,
    )
    return stack, ones


def test_extent_counts_the_scored_pixels_at_or_above_the_who_levels():
    # chla for the three NDCI values: 5, 15 and 30 µg/L (below 12, between 12 and 24, above 24).
    low, mid, high = LOW, MID, HIGH
    assert hazard.chla_ug_l(low) < 12 <= hazard.chla_ug_l(mid) < 24 <= hazard.chla_ug_l(high)
    stack, scored = _stack([[low, low, mid], [mid, high, high]])
    ext = bloom.extent(stack, scored)
    assert ext == {"pixels": 6, "share_above_12": 0.6667, "share_above_24": 0.3333}
    scored[1, :] = False  # only the top row is water: one of three at or above level 1
    assert bloom.extent(stack, scored)["share_above_12"] == pytest.approx(1 / 3, abs=1e-4)
    assert bloom.extent(stack, np.zeros_like(scored)) is None
    assert bloom.extent(stack, None) is None


def test_classes_and_png(tmp_path: Path):
    stack, scored = _stack([[LOW, MID, HIGH]])
    scored[0, 0] = False
    cls = bloom.classes(stack, scored)
    assert cls.tolist() == [[-1, 1, 2]]
    out = tmp_path / "x" / "map.png"
    bloom.render_png(cls, out)
    from PIL import Image

    img = Image.open(out)
    assert img.mode == "RGBA" and img.size == (3, 1)
    assert img.getpixel((0, 0))[3] == 0  # transparent outside the scored water
    assert img.getpixel((1, 0))[:3] == bloom.COLOURS[1][:3]
    assert img.getpixel((2, 0))[:3] == bloom.COLOURS[2][:3]


def test_compute_writes_the_map_only_with_a_georeference(tmp_path: Path):
    sid = uuid4()
    stack, scored = _stack([[MID, HIGH]])
    without = bloom.compute(stack, scored, sid, tmp_path)
    assert without is not None and "png_url" not in without
    stack, scored = _stack([[MID, HIGH]], bounds=(73.1, 33.7, 73.15, 33.72))
    with_map = bloom.compute(stack, scored, sid, tmp_path)
    assert with_map is not None
    assert with_map["png_url"] == f"/uploads/bloom/{sid}.png"
    assert with_map["bbox"] == [73.1, 33.7, 73.15, 33.72]
    assert (tmp_path / "bloom" / f"{sid}.png").exists()
    assert bloom.compute(stack, scored, sid, None)["pixels"] == 2  # no place to write: extent only


def test_the_extent_invariant():
    assert inv.bloom_extent_consistent(0.6, 0.3).passed
    assert inv.bloom_extent_consistent(0.0, 0.0).passed
    assert not inv.bloom_extent_consistent(0.3, 0.6).passed  # level 2 share above level 1 share
    assert not inv.bloom_extent_consistent(1.2, 0.3).passed
    assert not inv.bloom_extent_consistent(float("nan"), 0.0).passed
