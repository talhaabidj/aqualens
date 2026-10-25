"""Physics invariants: checks a code reviewer cannot fake.

Unit tests prove the code does what it says. These prove the *outputs*
still obey physics on real Sentinel-2 scenes:

- Water absorbs near-infrared and short-wave infrared almost completely, so
  the darkest decile of open-water pixels must be dark in NIR and the water
  median must be dark in SWIR. A wrong radiometric offset, a wrong scale or
  a mis-registered band breaks these immediately.
- Reflectance must stay physically bounded.
- A land control must not be classified as water.
- The same calm site must look the same across ESA processing baselines.
- No pixel that ESA's Scene Classification Layer labels as cloud, cloud shadow
  or thin cirrus may be scored (issue #3: cloud passes the water test).
- The water test must keep most of the clear pixels the Scene Classification
  Layer calls water (issue #4: a NIR/SWIR NDWI kept as little as 4.7 %).

Thresholds are deliberately loose bounds from the remote-sensing literature
(clear-water NIR reflectance ≈ 0.00–0.02; water SWIR ≈ 0) and are tuned
against the reference scenes; they flag gross errors, not subtle ones.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

DARK_NIR_P10_MAX = 0.03
WATER_SWIR_P50_MAX = 0.03
REFLECTANCE_RANGE = (-0.05, 1.2)
OUT_OF_RANGE_MAX_FRACTION = 0.01
LAND_WATER_FRACTION_MAX = 0.10
CROSS_BASELINE_NIR_P10_DELTA_MAX = 0.02
MIN_WATER_PIXELS = 30
CLOUD_SCORED_MAX_FRACTION = 0.0
SCL_WATER_KEPT_MIN = 0.60
GLINT_SWIR_P50_MAX = 0.03


@dataclass(frozen=True, slots=True)
class InvariantResult:
    name: str
    passed: bool
    value: float
    threshold: float
    detail: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _skip(name: str, detail: str) -> InvariantResult:
    return InvariantResult(
        name=name,
        passed=True,
        value=float("nan"),
        threshold=float("nan"),
        detail=f"skipped: {detail}",
    )


def dark_water_nir(nir: np.ndarray, water: np.ndarray) -> InvariantResult:
    """The darkest decile of open-water pixels must be dark in NIR."""
    name = "dark_water_nir_p10"
    n = int(water.sum())
    if n < MIN_WATER_PIXELS:
        return _skip(name, f"only {n} water pixels")
    p10 = float(np.nanpercentile(nir[water], 10))
    return InvariantResult(
        name,
        p10 <= DARK_NIR_P10_MAX,
        p10,
        DARK_NIR_P10_MAX,
        f"10th percentile of NIR reflectance over {n} water pixels",
    )


def dark_water_swir(swir: np.ndarray, water: np.ndarray) -> InvariantResult:
    """Open water absorbs SWIR: its median reflectance must be near zero."""
    name = "water_swir_p50"
    n = int(water.sum())
    if n < MIN_WATER_PIXELS:
        return _skip(name, f"only {n} water pixels")
    p50 = float(np.nanmedian(swir[water]))
    return InvariantResult(
        name,
        p50 <= WATER_SWIR_P50_MAX,
        p50,
        WATER_SWIR_P50_MAX,
        f"median SWIR reflectance over {n} water pixels",
    )


def reflectance_bounds(bands: dict[str, np.ndarray], valid: np.ndarray) -> InvariantResult:
    """Reflectance must stay physically bounded."""
    name = "reflectance_in_range"
    n = int(valid.sum())
    if n == 0:
        return _skip(name, "no valid pixels")
    lo, hi = REFLECTANCE_RANGE
    bad = 0
    for arr in bands.values():
        v = arr[valid]
        bad += int(np.count_nonzero((v < lo) | (v > hi)))
    frac = bad / (n * len(bands))
    return InvariantResult(
        name,
        frac <= OUT_OF_RANGE_MAX_FRACTION,
        frac,
        OUT_OF_RANGE_MAX_FRACTION,
        f"share of band values outside [{lo}, {hi}]",
    )


def land_control(water_fraction: float) -> InvariantResult:
    """A land-only control area must not be classified as water."""
    frac = water_fraction
    return InvariantResult(
        "land_control_not_water",
        frac <= LAND_WATER_FRACTION_MAX,
        frac,
        LAND_WATER_FRACTION_MAX,
        "water fraction of a land-only control area",
    )


def cloud_not_scored(cloudy: np.ndarray, scored: np.ndarray) -> InvariantResult:
    """No SCL cloud, cloud-shadow or cirrus pixel may reach the scored pixels.

    ``cloudy`` is the SCL cloud set on the scoring grid, ``scored`` the pixels the science keeps.
    A cloud pixel kept in the score is not a matter of degree, so the limit is zero.
    """
    name = "cloud_pixels_scored"
    n = int(scored.sum())
    if n == 0:
        return _skip(name, "no valid pixels")
    frac = int(np.count_nonzero(cloudy & scored)) / n
    return InvariantResult(
        name,
        frac <= CLOUD_SCORED_MAX_FRACTION,
        frac,
        CLOUD_SCORED_MAX_FRACTION,
        "share of scored pixels that the SCL labels cloud, cloud shadow or thin cirrus",
    )


def scl_water_kept(scl_water: np.ndarray, water: np.ndarray) -> InvariantResult:
    """The water test keeps at least SCL_WATER_KEPT_MIN of the clear pixels the SCL calls water.

    ``scl_water`` is SCL class 6 on the scoring grid, restricted to valid (clear) pixels. Sen2Cor
    misses some bright, turbid or algal water, so the limit is loose: it catches a broken water
    test, not a disagreement at the margins.
    """
    name = "scl_water_kept"
    n = int(scl_water.sum())
    if n < MIN_WATER_PIXELS:
        return _skip(name, f"only {n} SCL water pixels")
    frac = int(np.count_nonzero(scl_water & water)) / n
    return InvariantResult(
        name,
        frac >= SCL_WATER_KEPT_MIN,
        frac,
        SCL_WATER_KEPT_MIN,
        "share of clear SCL-water pixels that the NDWI ∧ MNDWI water test keeps (at least)",
    )


def glint_lowers_confidence(swir_water_p50: float | None, confidence_level: str) -> InvariantResult:
    """On a sun-glint reference scene the glint guard must fire: confidence is not "high".

    Glint lifts every band, so a scene with bright SWIR over water must never be presented with
    full confidence (product plan S5).
    """
    value = float("nan") if swir_water_p50 is None else swir_water_p50
    return InvariantResult(
        "glint_lowers_confidence",
        confidence_level != "high",
        value,
        GLINT_SWIR_P50_MAX,
        f"median SWIR over water (glint above the limit); confidence {confidence_level}",
    )


def cross_baseline_nir(before_p10: float, after_p10: float) -> InvariantResult:
    """A calm site must look the same before and after ESA's 2022 baseline change."""
    delta = abs(after_p10 - before_p10)
    return InvariantResult(
        "cross_baseline_nir_p10",
        delta <= CROSS_BASELINE_NIR_P10_DELTA_MAX,
        delta,
        CROSS_BASELINE_NIR_P10_DELTA_MAX,
        "change in dark-water NIR between pre- and post-2022 baselines at a calm site",
    )


def bloom_extent_consistent(share_above_12: float, share_above_24: float) -> InvariantResult:
    """The published bloom extent must be a share, and the share at or above WHO alert level 2
    can never exceed the share at or above level 1 (the same pixels, a higher line)."""
    ok = (
        0.0 <= share_above_24 <= share_above_12 <= 1.0
        and np.isfinite(share_above_12)
        and np.isfinite(share_above_24)
    )
    return InvariantResult(
        "bloom_extent_consistent",
        bool(ok),
        float(share_above_12 - share_above_24),
        0.0,
        "share of scored water at or above WHO level 1 minus the share at or above level 2 (>= 0, both in [0, 1])",
    )
