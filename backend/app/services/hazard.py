"""The water-quality hazard: what the satellite says about the water itself.

The hazard is built only from signals of a water-quality problem:

- **NDCI**, chlorophyll-a (algae, possible bloom),
- **NDTI**, turbidity (suspended sediment),
- **NDVI over water**, floating biomass or vegetation encroaching on the water.

How well the satellite saw the water (how much clear water there was, cloud, glint, shoreline
mixing, statistical spread) is *confidence*, reported next to the hazard by
:mod:`app.services.confidence`. It never moves the hazard. Before October 2026, two "weak water
signal" penalties (low NDWI, low MNDWI; 25 % of the weight) were added to the hazard, so an
uncertain view of clean water read as risk.

Two views of the same water are combined, and the hazard is the larger:

1. **WHO chlorophyll** — chlorophyll-a is estimated from NDCI with Mishra & Mishra (2012) and
   placed on the WHO (2021) recreational alert levels: 12 µg/L (alert level 1) is the start of
   *medium*, 24 µg/L (alert level 2) the start of *high*. This is the only part of the score a
   laboratory can check: on 213 NOAA western Lake Erie lab samples it places 58 % of looks in the
   lab's own WHO band and flags all 3 samples above the EPA microcystin limit. The weighted
   indices alone placed 33 % and flagged 1 of 3, because they never reached *medium* below about
   50 µg/L.
2. **Weighted indices** — chlorophyll, turbidity and floating biomass, with the original
   proportions (40 : 25 : 10) rescaled to sum to 1, each a linear ramp over a published range.
   Turbidity or biomass can raise the hazard above the chlorophyll view; they never lower it.

Every function here is pure and vectorised: ``hazard`` accepts scalars or equal-shape arrays, so
the same formula scores one assessment and a bootstrap of thousands. O(n) in the inputs.
"""

from __future__ import annotations

import numpy as np

MISHRA_2012 = (14.039, 86.115, 194.325)
"""Chl-a (µg/L) = a + b·NDCI + c·NDCI² (Mishra & Mishra 2012, Remote Sens. Environ. 117)."""

WHO_CHLA_BANDS_UG_L = (12.0, 24.0)
"""WHO (2021) recreational alert levels 1 and 2 for chlorophyll-a."""

_VERTEX = -MISHRA_2012[1] / (2 * MISHRA_2012[2])
CHLA_FLOOR_UG_L = MISHRA_2012[0] + MISHRA_2012[1] * _VERTEX + MISHRA_2012[2] * _VERTEX**2
"""The quadratic's minimum (about 4.5 µg/L): the lowest chlorophyll NDCI can express."""

CHLA_ANCHORS = (
    (CHLA_FLOOR_UG_L, WHO_CHLA_BANDS_UG_L[0], WHO_CHLA_BANDS_UG_L[1], 2 * WHO_CHLA_BANDS_UG_L[1]),
    (0.0, 1 / 3, 2 / 3, 1.0),
)
"""Chl-a -> hazard: no signal 0, alert level 1 the medium edge, level 2 the high edge, twice level 2
the top. Linear between anchors."""

WEIGHTS: dict[str, float] = {
    "ndci": 8 / 15,  # 0.533
    "ndti": 5 / 15,  # 0.333
    "ndvi_shore": 2 / 15,  # 0.133
}

RANGES: dict[str, tuple[float, float]] = {
    "ndci": (-0.1, 0.5),  # background chlorophyll -> strong bloom (Mishra & Mishra 2012)
    "ndti": (-0.2, 0.6),  # clear -> highly turbid (Lacaux et al. 2007)
    "ndvi_shore": (0.0, 0.6),  # no vegetation -> dense floating biomass
}


def ramp(value: np.ndarray | float, low: float, high: float) -> np.ndarray | float:
    """Linear ramp from ``low`` (0) to ``high`` (1), clipped. NaN (no signal) counts as 0."""
    scaled = np.clip((np.asarray(value, dtype=float) - low) / (high - low), 0.0, 1.0)
    scaled = np.nan_to_num(scaled, nan=0.0)
    return float(scaled) if scaled.ndim == 0 else scaled


def chla_ug_l(ndci: np.ndarray | float) -> np.ndarray | float:
    """Chlorophyll-a (µg/L) from NDCI (Mishra & Mishra 2012).

    The quadratic is U-shaped with its minimum at NDCI = -b/2c (about -0.22); below that it would
    rise again, which is physically meaningless, so NDCI is held at the vertex there.
    """
    a, b, c = MISHRA_2012
    n = np.maximum(np.asarray(ndci, dtype=float), _VERTEX)
    out = a + b * n + c * n * n
    return float(out) if out.ndim == 0 else out


def who_chlorophyll(ndci: np.ndarray | float) -> np.ndarray | float:
    """Hazard from estimated chlorophyll-a on the WHO alert levels, in ``[0, 1]``. NaN -> 0."""
    chla = np.asarray(chla_ug_l(ndci), dtype=float)
    out = np.nan_to_num(np.interp(chla, *CHLA_ANCHORS), nan=0.0)
    return float(out) if out.ndim == 0 else out


def terms(
    ndci: np.ndarray | float, ndti: np.ndarray | float, ndvi: np.ndarray | float
) -> dict[str, np.ndarray | float]:
    """Each weighted hazard term, in ``[0, weight]``."""
    values = {"ndci": ndci, "ndti": ndti, "ndvi_shore": ndvi}
    return {k: WEIGHTS[k] * ramp(values[k], *RANGES[k]) for k in WEIGHTS}


def weighted(
    ndci: np.ndarray | float, ndti: np.ndarray | float, ndvi: np.ndarray | float
) -> np.ndarray | float:
    """The weighted-index view: the sum of :func:`terms`, in ``[0, 1]``."""
    parts = terms(ndci, ndti, ndvi)
    total = parts["ndci"] + parts["ndti"] + parts["ndvi_shore"]
    return float(total) if np.ndim(total) == 0 else total


def hazard(
    ndci: np.ndarray | float, ndti: np.ndarray | float, ndvi: np.ndarray | float
) -> np.ndarray | float:
    """The hazard in ``[0, 1]``: the larger of :func:`who_chlorophyll` and :func:`weighted`."""
    out = np.maximum(who_chlorophyll(ndci), weighted(ndci, ndti, ndvi))
    return float(out) if np.ndim(out) == 0 else out
