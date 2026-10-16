"""Vegetation Condition Index (VCI) and drought class for an area.

VCI = 100 · (NDVI − NDVI_min) / (NDVI_max − NDVI_min), per pixel, where NDVI_min and NDVI_max are
the multi-year extremes of that pixel for the same time of year (Kogan 1995). VCI near 0 means
vegetation as poor as the worst year on record; near 100, as good as the best.

Classes on the area's median VCI (Kogan 1995; used by FAO ASIS): below 10 extreme drought,
10-20 severe, 20-30 moderate, 30-40 mild, 40 and above none.

Pixels with no range (NDVI_max <= NDVI_min) or no data (NaN) are excluded and counted.
O(n) in pixels; standard library only.
"""

from __future__ import annotations

import math
import statistics
from typing import Any

CLASSES = ((10.0, "extreme"), (20.0, "severe"), (30.0, "moderate"), (40.0, "mild"))
DROUGHT_VCI = 40.0


def vci(ndvi: float, ndvi_min: float, ndvi_max: float) -> float | None:
    """Per-pixel VCI in [0, 100], or None when the pixel has no usable range or data."""
    if any(math.isnan(v) for v in (ndvi, ndvi_min, ndvi_max)) or ndvi_max <= ndvi_min:
        return None
    return 100.0 * min(max((ndvi - ndvi_min) / (ndvi_max - ndvi_min), 0.0), 1.0)


def drought_class(vci_value: float) -> str:
    for limit, name in CLASSES:
        if vci_value < limit:
            return name
    return "none"


def score(inputs: dict[str, Any]) -> dict[str, Any]:
    """The scorer the Science Gate calls: per-pixel lists in, area summary out."""
    values = [
        v
        for v in (vci(n, lo, hi) for n, lo, hi in zip(inputs["ndvi"], inputs["ndvi_min"], inputs["ndvi_max"], strict=True))
        if v is not None
    ]  # fmt: skip
    if not values:
        return {"vci_median": float("nan"), "drought_share": float("nan"), "class": "no data",
                "pixels_used": 0}  # fmt: skip
    median = statistics.median(values)
    return {
        "vci_median": round(median, 2),
        "drought_share": round(sum(v < DROUGHT_VCI for v in values) / len(values), 4),
        "class": drought_class(median),
        "pixels_used": len(values),
    }
