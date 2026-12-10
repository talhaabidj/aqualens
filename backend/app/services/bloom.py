"""Where the algae is: a per-pixel chlorophyll map over the scored water, and the bloom extent.

An assessment gives one number for the outline. A manager also asks *where*: which bay, which
shore, how much of the water is over the WHO alert levels. This module takes the same pixels the
score was built from (the scored water mask of :func:`app.services.indices.compute_all`) and the
same chlorophyll rule (NDCI, Mishra & Mishra 2012, :func:`app.services.hazard.chla_ug_l`), and
reports:

- ``share_above_12`` and ``share_above_24``: the share of scored water pixels whose estimate is at
  or above WHO alert level 1 and level 2 (``hazard.WHO_CHLA_BANDS_UG_L``);
- a PNG the web app lays over the satellite picture: amber for level 1, red for level 2, a faint
  teal for water below level 1, transparent elsewhere, with the picture's lon/lat ``bbox``.

The shares are a published number, so Earth Truth checks them on every reference scene
(:func:`app.science.invariants.bloom_extent_consistent`). The map never changes a score.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np

from app.services import hazard, indices
from app.services.satellite.base import BandStack

LOGGER = logging.getLogger(__name__)
LEVEL_1, LEVEL_2 = hazard.WHO_CHLA_BANDS_UG_L
# RGBA for below level 1, level 1, level 2 (the web app's risk colours, half transparent).
COLOURS = {0: (45, 212, 191, 70), 1: (245, 158, 11, 170), 2: (225, 29, 72, 190)}
SUBDIR = "bloom"

# From this share of the scored water at or above WHO alert level 1, a Low result warns about
# patches (Medium and High already say the water is at that level; the web page uses the same rule).
PATCH_SHARE = 0.1


def patch_warning(share_above_12: float | None, level: str | None) -> str | None:
    """The line a Low result adds when algae reaches the WHO alert level over a real part of the
    water; the level is kept. Medium and High already say the water is at that level, so they get no
    line. None below PATCH_SHARE, without an extent or without a level."""
    if level != "low" or share_above_12 is None or share_above_12 < PATCH_SHARE:
        return None
    # Half up, as the web page does (Python's round() goes half to even: 38.5 would read 38 here
    # and 39 on the page).
    percent = int(share_above_12 * 100 + 0.5)
    # "Patches" only while it is less than half the water.
    lead = "Most of this water reaches" if percent >= 50 else "Patches of this water reach"
    return (
        f"{lead} the WHO alert level ({percent} % of the water scored): "
        "avoid green or scummy areas."
    )


def extent(stack: BandStack, scored: np.ndarray | None) -> dict[str, Any] | None:
    """The shares of scored water at or above the WHO alert levels, or None without scored water."""
    if scored is None or not scored.any():
        return None
    ndci = indices.compute_ndci(stack)
    chla = np.asarray(hazard.chla_ug_l(ndci), dtype=float)
    valid = scored & np.isfinite(chla)
    n = int(np.count_nonzero(valid))
    if n == 0:
        return None
    values = chla[valid]
    return {
        "pixels": n,
        "share_above_12": round(float(np.count_nonzero(values >= LEVEL_1)) / n, 4),
        "share_above_24": round(float(np.count_nonzero(values >= LEVEL_2)) / n, 4),
    }


def classes(stack: BandStack, scored: np.ndarray) -> np.ndarray:
    """Per pixel: -1 outside the scored water, else 0, 1 or 2 for the WHO band."""
    ndci = indices.compute_ndci(stack)
    chla = np.asarray(hazard.chla_ug_l(ndci), dtype=float)
    out = np.full(chla.shape, -1, dtype=np.int8)
    valid = scored & np.isfinite(chla)
    out[valid] = 0
    out[valid & (chla >= LEVEL_1)] = 1
    out[valid & (chla >= LEVEL_2)] = 2
    return out


def render_png(cls: np.ndarray, path: Path) -> None:
    """Write the class raster as an RGBA PNG (transparent outside the scored water)."""
    from PIL import Image

    rgba = np.zeros((*cls.shape, 4), dtype=np.uint8)
    for value, colour in COLOURS.items():
        rgba[cls == value] = colour
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(path, format="PNG", optimize=True)


def compute(
    stack: BandStack, scored: np.ndarray | None, session_id: UUID, upload_dir: Path | None
) -> dict[str, Any] | None:
    """The extent, and the map when the stack knows where it is (``bounds_lonlat``) and a place to
    write it. Never raises: a map that cannot be made is a missing map, the extent stays."""
    result = extent(stack, scored)
    if result is None or scored is None:
        return None
    if stack.bounds_lonlat is not None and upload_dir is not None:
        try:
            path = Path(upload_dir) / SUBDIR / f"{session_id}.png"
            render_png(classes(stack, scored), path)
            result["png_url"] = f"/uploads/{SUBDIR}/{session_id}.png"
            result["bbox"] = [round(float(v), 6) for v in stack.bounds_lonlat]
        except Exception:
            LOGGER.exception("Bloom map for session %s could not be written", session_id)
    return result
