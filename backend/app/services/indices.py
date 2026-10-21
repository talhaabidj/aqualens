"""Spectral index band math.

Each ``compute_*`` function is a pure function over numpy arrays. The
formulas follow the standard remote-sensing definitions documented in
``docs/spectral_indices.md``. Division-by-zero is guarded by replacing
zero denominators with NaN so downstream aggregation can mask them out.

The :func:`aggregate_index` helper computes the median (robust to the few
mixed or glinting pixels a water area always has), standard deviation, min
and max for one index across the *scored* water pixels: the water test
(NDWI ∧ MNDWI) minus the pixels that touch land (:func:`scoring_mask`).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.models.spectral_index import IndexName
from app.services.satellite.base import BandStack
from app.utils.numbers import NOT_MEASURABLE


def _safe_div(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    den_safe = np.where(np.abs(den) < 1e-9, np.nan, den)
    return np.asarray(num / den_safe)


def compute_ndwi(stack: BandStack) -> np.ndarray:
    """NDWI = (Green - NIR) / (Green + NIR) (McFeeters 1996), the open-water index.

    Until October 2026 this was ``(NIR - SWIR) / (NIR + SWIR)``, Gao's (1996) index of
    *vegetation* water content. Over clear water both NIR and SWIR sit near zero (about 0.007 on
    Lake Erie), so its sign was noise: the water test kept as little as 4.7 % of the pixels
    Sentinel-2's own scene classification calls water (issue #4).
    """
    return _safe_div(stack.green - stack.nir, stack.green + stack.nir)


def compute_mndwi(stack: BandStack) -> np.ndarray:
    """MNDWI = (Green - SWIR) / (Green + SWIR)."""
    return _safe_div(stack.green - stack.swir, stack.green + stack.swir)


def compute_ndti(stack: BandStack) -> np.ndarray:
    """NDTI = (Red - Green) / (Red + Green)."""
    return _safe_div(stack.red - stack.green, stack.red + stack.green)


def compute_ndci(stack: BandStack) -> np.ndarray:
    """NDCI = (RedEdge - Red) / (RedEdge + Red)."""
    return _safe_div(stack.red_edge - stack.red, stack.red_edge + stack.red)


def compute_ndvi(stack: BandStack) -> np.ndarray:
    """NDVI = (NIR - Red) / (NIR + Red)."""
    return _safe_div(stack.nir - stack.red, stack.nir + stack.red)


def compute_wri(stack: BandStack) -> np.ndarray:
    """WRI = (Green + Red) / (NIR + SWIR)."""
    return _safe_div(stack.green + stack.red, stack.nir + stack.swir)


@dataclass(slots=True, frozen=True)
class IndexAggregate:
    """Aggregated statistics for one index across the water mask."""

    name: IndexName
    value: float
    min_value: float
    max_value: float
    stddev: float
    sample_count: int
    interpretation: str
    bands: list[str]
    # Robust spread and how much independent evidence the pixels carry (informative only; they
    # never enter the score): median absolute deviation, and the effective sample size.
    mad: float = float("nan")
    n_effective: int | None = None


def effective_n(array: np.ndarray, valid: np.ndarray, block_rows: int = 256) -> int:
    """Effective number of independent pixels: n (1 - rho) / (1 + rho).

    Neighbouring water pixels are strongly correlated, so n pixels carry far less independent
    evidence than n samples. rho is the lag-1 correlation over horizontally and vertically adjacent
    valid pixel pairs (the AR(1) approximation of Bayley & Hammersley 1946), clipped to [0, 0.99].
    The correlation is accumulated from running sums over blocks of ``block_rows`` rows, so a large
    water body never needs full-size copies. O(n) time, O(block_rows x width) memory.
    """
    n = int(valid.sum())
    if n < 3 or array.ndim != 2:
        return n
    rows = array.shape[0]
    sums = np.zeros(6)  # pairs, sum a, sum b, sum a^2, sum b^2, sum ab
    # Shifted by the first valid value, the one-pass sums do not cancel: a constant field gives
    # exactly zero variance instead of rounding noise.
    shift = float(array.ravel()[int(valid.argmax())])

    def add(a: np.ndarray, b: np.ndarray) -> None:
        a, b = a.astype(np.float64) - shift, b.astype(np.float64) - shift
        sums[:] += (a.size, a.sum(), b.sum(), (a * a).sum(), (b * b).sum(), (a * b).sum())

    for r0 in range(0, rows, block_rows):
        r1 = min(r0 + block_rows, rows)
        blk, ok = array[r0:r1], valid[r0:r1]
        h = ok[:, :-1] & ok[:, 1:]
        add(blk[:, :-1][h], blk[:, 1:][h])
        top = min(r1, rows - 1)  # vertical pairs (r, r + 1) for r0 <= r < top
        if top > r0:
            v = valid[r0:top] & valid[r0 + 1 : top + 1]
            add(array[r0:top][v], array[r0 + 1 : top + 1][v])
    pairs, sa, sb, saa, sbb, sab = sums
    var_a, var_b = pairs * saa - sa * sa, pairs * sbb - sb * sb
    if pairs < 3 or var_a <= 1e-12 * pairs * saa or var_b <= 1e-12 * pairs * sbb:
        return n
    rho = float((pairs * sab - sa * sb) / np.sqrt(var_a * var_b))
    if not np.isfinite(rho):  # degenerate pairs: no evidence of dependence
        return n
    rho = min(max(rho, 0.0), 0.99)
    return max(1, round(n * (1 - rho) / (1 + rho)))


_BAND_MAP: dict[IndexName, list[str]] = {
    IndexName.NDWI: ["B03 (Green)", "B08 (NIR)"],
    IndexName.MNDWI: ["B03 (Green)", "B11 (SWIR)"],
    IndexName.NDTI: ["B04 (Red)", "B03 (Green)"],
    IndexName.NDCI: ["B05 (Red Edge)", "B04 (Red)"],
    IndexName.NDVI: ["B08 (NIR)", "B04 (Red)"],
    IndexName.WRI: ["B03 (Green)", "B04 (Red)", "B08 (NIR)", "B11 (SWIR)"],
}


def water_mask(
    stack: BandStack,
    ndwi_threshold: float = 0.0,
    mndwi_threshold: float = 0.0,
) -> np.ndarray:
    """Boolean mask for likely-water pixels: NDWI > 0 **and** MNDWI > 0.

    Water reflects more green than near infrared (NDWI, McFeeters 1996) and
    more green than shortwave infrared (MNDWI, Xu 2006). Each alone has known
    false positives: NDWI over built-up surfaces and shadow, MNDWI over some
    bright soils. Requiring both keeps open water and drops those. On the 14
    reference scenes this keeps 71-100 % of the pixels Sentinel-2's scene
    classification calls water, against 4.7-100 % for the old NIR/SWIR NDWI.

    References: McFeeters, S. K. (1996), Int. J. Remote Sensing 17(7),
    1425-1432. Xu, H. (2006), Int. J. Remote Sensing 27(14), 3025-3033.
    """
    ndwi = compute_ndwi(stack)
    mndwi = compute_mndwi(stack)
    return np.asarray(
        stack.valid_mask
        & np.isfinite(ndwi)
        & np.isfinite(mndwi)
        & (ndwi > ndwi_threshold)
        & (mndwi > mndwi_threshold)
    )


MIN_WATER_PIXELS = 50
"""Fewest scored water pixels (0.5 ha at 10 m) for a published score; fewer is "insufficient"."""


def _dilate(mask: np.ndarray) -> np.ndarray:
    """Binary dilation with a 3x3 cross; pixels outside the array count as False. O(n)."""
    padded = np.pad(mask, 1, constant_values=False)
    return np.asarray(
        padded[1:-1, 1:-1]
        | padded[:-2, 1:-1]
        | padded[2:, 1:-1]
        | padded[1:-1, :-2]
        | padded[1:-1, 2:]
    )


def scoring_mask(stack: BandStack, water: np.ndarray | None = None) -> tuple[np.ndarray, bool]:
    """Water pixels that are scored, and whether only shoreline pixels were left.

    A 10 m pixel next to land mixes land and water reflectance (the adjacency effect), which
    inflates chlorophyll and vegetation signals at every shore. Water pixels touching a *valid
    land* pixel are dropped. The edge of the analysis window and masked cloud are not land, so
    open water at the window edge is kept. When that leaves fewer than
    :data:`MIN_WATER_PIXELS` (a river reach, a small pond), all water pixels are scored and the
    second value is True, which lowers confidence. O(n).
    """
    water = water_mask(stack) if water is None else water
    land = stack.valid_mask & ~water
    core = water & ~_dilate(land)
    if int(np.count_nonzero(core)) >= MIN_WATER_PIXELS:
        return core, False
    return water, bool(np.count_nonzero(water))


def _interpret(name: IndexName, value: float) -> str:
    match name:
        case IndexName.NDWI:
            if value > 0.3:
                return "clear open water"
            if value > 0.0:
                return "water present, possibly turbid, algal or mixed"
            return "land-dominated; little open water"
        case IndexName.MNDWI:
            if value > 0.3:
                return "strong water signal even in urban context"
            if value > 0.0:
                return "water present; some confusion with built-up surfaces possible"
            return "non-water dominant"
        case IndexName.NDTI:
            if value > 0.4:
                return "high turbidity"
            if value > 0.2:
                return "elevated turbidity"
            if value > 0.0:
                return "moderate clarity"
            return "low turbidity"
        case IndexName.NDCI:
            if value > 0.2:
                return "high chlorophyll-a; possible bloom signal"
            if value > 0.05:
                return "elevated chlorophyll-a"
            if value > -0.05:
                return "background chlorophyll"
            return "very low chlorophyll signal"
        case IndexName.NDVI:
            if value > 0.5:
                return "dense shoreline vegetation"
            if value > 0.2:
                return "active vegetation present"
            if value > 0.0:
                return "sparse vegetation or stressed canopy"
            return "no vegetation signal over the water mask"
        case IndexName.WRI:
            if value > 2.5:
                return "strong open-water moisture signature"
            if value >= 1.0:
                return "wet surface or shallow water"
            return "dry surface dominant"


def aggregate_index(
    name: IndexName, array: np.ndarray, mask: np.ndarray, *, describe_land: bool = True
) -> IndexAggregate:
    """Median (robust to mixed and glinting pixels), spread and range of ``array`` over ``mask``.

    When the mask is empty (a land area) and ``describe_land`` is set, every finite pixel is
    described instead, so a land or mixed area still gets descriptive numbers; confidence marks
    such an assessment as having too little water to score. O(n).
    """
    if mask.shape != array.shape:
        raise ValueError("mask and array shapes must match")
    valid = mask & np.isfinite(array)
    samples = array[valid]
    if samples.size == 0 and describe_land:
        valid = np.isfinite(array)
        samples = array[valid]
    value = float(np.median(samples)) if samples.size else float("nan")
    min_val = float(np.min(samples)) if samples.size else float("nan")
    max_val = float(np.max(samples)) if samples.size else float("nan")
    stddev = float(np.std(samples)) if samples.size else float("nan")
    mad = float(np.median(np.abs(samples - value))) if samples.size else float("nan")
    return IndexAggregate(
        name=name,
        value=value,
        min_value=min_val,
        max_value=max_val,
        stddev=stddev,
        sample_count=int(samples.size),
        # No measurable pixel: say so, never the reading of a value that was not measured.
        interpretation=(
            _interpret(name, value) if np.isfinite(value) else f"{NOT_MEASURABLE} over this water"
        ),
        bands=_BAND_MAP[name],
        mad=mad,
        n_effective=effective_n(array, valid),
    )


# The bands each index is a ratio of. Where one of them reads at or below zero (dark water under
# the BOA offset, clipped to 0 by bandstack_from_cut), the ratio is exactly +1 or -1 whatever the
# water is, so such a pixel says nothing about that index.
_INPUTS: dict[IndexName, tuple[str, ...]] = {
    IndexName.NDWI: ("green", "nir"),
    IndexName.MNDWI: ("green", "swir"),
    IndexName.NDTI: ("red", "green"),
    IndexName.NDCI: ("red_edge", "red"),
    IndexName.NDVI: ("nir", "red"),
    IndexName.WRI: ("green", "red", "nir", "swir"),
}


def measurable(stack: BandStack, name: IndexName) -> np.ndarray:
    """Pixels where every band of index ``name`` reads above zero. O(n).

    QA doc 27, H5: at Indus (Hyderabad) 71 % of the scored water read 0 in near infrared, so the
    published NDVI median was exactly -1.000 (and NDWI +1.000) whatever the water held; from the
    pixels that read above zero NDVI is -0.79. The water test still uses every pixel (dark water
    is water); only the index medians and the confidence interval leave such pixels out.
    """
    ok = np.ones(stack.green.shape, dtype=bool)
    for band in _INPUTS[name]:
        ok &= getattr(stack, band) > 0
    return ok


_COMPUTERS = {
    IndexName.NDWI: compute_ndwi,
    IndexName.MNDWI: compute_mndwi,
    IndexName.NDTI: compute_ndti,
    IndexName.NDCI: compute_ndci,
    IndexName.NDVI: compute_ndvi,
    IndexName.WRI: compute_wri,
}


@dataclass(slots=True, frozen=True)
class IndexBundle:
    """Aggregated indices for a scene, plus what confidence needs to know about the water."""

    aggregates: list[IndexAggregate]
    water_fraction: float
    """Fraction of valid pixels passing the NDWI ∧ MNDWI water test."""
    water_pixels: int = 0
    """Pixels passing the water test."""
    scored_pixels: int = 0
    """Water pixels the indices were computed over (:func:`scoring_mask`)."""
    shoreline_only: bool = False
    """True when every water pixel touches land, so shoreline pixels had to be scored."""
    scored: np.ndarray | None = None
    """The scored-pixel mask, for confidence statistics."""


def compute_all(stack: BandStack) -> IndexBundle:
    """Compute every index over the scored water pixels and report water coverage.

    The water fraction (water-test pixels over valid pixels) lets downstream code decide whether
    the AOI is a body of water, a mixed area or land. O(n) in pixels.
    """
    mask = water_mask(stack)
    ndwi = compute_ndwi(stack)
    mndwi = compute_mndwi(stack)
    # Only count pixels where both indices that decide the mask were
    # finite — anything else can't be classified water vs land.
    valid = stack.valid_mask & np.isfinite(ndwi) & np.isfinite(mndwi)
    valid_count = int(np.count_nonzero(valid))
    water_count = int(np.count_nonzero(mask))
    fraction = water_count / valid_count if valid_count > 0 else 0.0
    scored, shoreline_only = scoring_mask(stack, mask)
    has_water = bool(scored.any())
    aggregates = [
        # Over water, an index with too few measurable pixels is unknown (NaN), never a
        # description of the land around it; a land area is still described (no water at all).
        aggregate_index(
            name, fn(stack), scored & measurable(stack, name), describe_land=not has_water
        )
        for name, fn in _COMPUTERS.items()
    ]
    return IndexBundle(
        aggregates=aggregates,
        water_fraction=fraction,
        water_pixels=water_count,
        scored_pixels=int(np.count_nonzero(scored)),
        shoreline_only=shoreline_only,
        scored=scored,
    )
