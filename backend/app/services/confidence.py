"""How well the satellite saw the water: confidence, reported next to the hazard, never in it.

The hazard (:mod:`app.services.hazard`) says what the water looks like. This module says how much
to trust that, from the same pixels:

- **Enough water** — fewer than :data:`~app.services.indices.MIN_WATER_PIXELS` scored water
  pixels (0.5 ha) is *insufficient*: the assessment is shown as "not enough clear water to
  score", and no alert or sampling priority is based on it.
- **Cloud** — share of the area's pixels removed as cloud, shadow or cirrus (SCL).
- **Glint or haze** — clear water absorbs shortwave infrared, so a median SWIR (B11) reflectance
  over the scored water above 0.03 (the Earth Truth dark-water limit) means sun glint, haze or
  a surface film is lifting every band.
- **Bright near-infrared** — clear water absorbs near-infrared (NIR, B08: about 0.00-0.02), so a
  10th percentile of NIR over the water pixels above 0.03 (the Earth Truth dark-water limit)
  means haze, sun glint or sediment is lifting even the darkest water. These are the pixels and
  the limit of the Earth Truth check ``dark_water_nir_p10``. Turbid or bloom water also reads
  bright, so the reason says the chlorophyll estimate is less reliable, not that it is wrong.
  It lowers confidence only: the score and the level are untouched.
- **Shoreline only** — every water pixel touches land, so mixed shore pixels had to be scored.
- **Statistical spread** — a 90 % interval on the hazard from a pixel bootstrap.

Each problem lowers the level one step: none is *high*, one *medium*, two or more *low*.

The bootstrap resamples scored pixels with replacement (:data:`RESAMPLES` times, a fixed seed so
the same scene always gives the same interval), takes each resample's median NDCI, NDTI and
NDVI, and scores them with the production hazard. Neighbouring pixels are correlated, so a pixel
bootstrap understates the true uncertainty; the sampling planner therefore uses it only to widen
its spread, never to narrow it (app.services.planner.sigma_for). Cost: O(B·n) with n capped at
:data:`MAX_PIXELS`, about 10 ms.

Chlorophyll-a is estimated from the median NDCI with Mishra & Mishra (2012), labelled
experimental: on 213 western Lake Erie lab samples its median error is about 8 µg/L and it reads
low (``/verified``).
"""

from __future__ import annotations

import warnings
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from app.models.spectral_index import IndexName
from app.science import invariants as inv
from app.services import hazard
from app.services.indices import (
    MIN_WATER_PIXELS,
    IndexBundle,
    compute_ndci,
    compute_ndti,
    compute_ndvi,
    measurable,
    water_mask,
)
from app.services.satellite.base import BandStack

GLINT_SWIR_P50_MAX = 0.03
CLOUD_FRACTION_MAX = 0.30
CI_WIDTH_MAX = 0.10  # 10 score points
RESAMPLES = 200
MAX_PIXELS = 4000
SEED = 20261015

LEVELS = ("high", "medium", "low")


@dataclass(slots=True)
class Confidence:
    """The confidence report for one assessment (stored as JSON on the session)."""

    level: str
    """``high``, ``medium``, ``low`` or ``insufficient``."""
    reasons: list[str] = field(default_factory=list)
    water_pixels: int = 0
    scored_pixels: int = 0
    water_fraction: float = 0.0
    cloud_fraction: float | None = None
    swir_water_p50: float | None = None
    hazard_ci: tuple[float, float] | None = None
    """90 % bootstrap interval of the satellite hazard (0-1), before field evidence."""
    chla_ug_l: float | None = None
    """Experimental chlorophyll-a estimate (Mishra & Mishra 2012), µg/L."""

    @property
    def insufficient(self) -> bool:
        return self.level == "insufficient"

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["hazard_ci"] = list(self.hazard_ci) if self.hazard_ci else None
        return d


def hazard_interval(
    ndci: np.ndarray, ndti: np.ndarray, ndvi: np.ndarray, *, resamples: int = RESAMPLES
) -> tuple[float, float] | None:
    """90 % pixel-bootstrap interval of the hazard of the medians. Deterministic (fixed seed).

    A pixel where an index is not measurable (NaN: one of its bands at or below zero) still counts
    for the other two; each median leaves out the pixels its index cannot use, as the published
    medians do (app.services.indices.measurable).
    """
    ok = np.isfinite(ndci) | np.isfinite(ndti) | np.isfinite(ndvi)
    ndci, ndti, ndvi = ndci[ok], ndti[ok], ndvi[ok]
    n = ndci.size
    if n < MIN_WATER_PIXELS:
        return None
    rng = np.random.default_rng(SEED)
    if n > MAX_PIXELS:
        keep = rng.choice(n, MAX_PIXELS, replace=False)
        ndci, ndti, ndvi, n = ndci[keep], ndti[keep], ndvi[keep], MAX_PIXELS
    idx = rng.integers(0, n, size=(resamples, n))
    with warnings.catch_warnings():  # a resample with no measurable pixel for an index: NaN, 0
        warnings.simplefilter("ignore", RuntimeWarning)
        scores = hazard.hazard(
            np.nanmedian(ndci[idx], axis=1),
            np.nanmedian(ndti[idx], axis=1),
            np.nanmedian(ndvi[idx], axis=1),
        )
    lo, hi = np.percentile(scores, [5, 95])
    return round(float(lo), 4), round(float(hi), 4)


def chla_estimate(ndci_median: float) -> float | None:
    """Chlorophyll-a (µg/L) from the median NDCI (Mishra & Mishra 2012); None without a value."""
    if not np.isfinite(ndci_median):
        return None
    return round(float(hazard.chla_ug_l(ndci_median)), 1)


def assess(stack: BandStack, bundle: IndexBundle) -> Confidence:
    """The confidence report for a scene's stack and its computed indices. O(n)."""
    cloud = stack.cloud_pixels / stack.aoi_pixels if stack.aoi_pixels else None
    report = Confidence(
        level="insufficient",
        water_pixels=bundle.water_pixels,
        scored_pixels=bundle.scored_pixels,
        water_fraction=round(bundle.water_fraction, 4),
        cloud_fraction=None if cloud is None else round(cloud, 4),
    )
    if bundle.scored is None or bundle.scored_pixels < MIN_WATER_PIXELS:
        report.reasons.append(
            f"only {bundle.scored_pixels} clear water pixels; at least {MIN_WATER_PIXELS} "
            "(0.5 ha) are needed to score the water"
        )
        return report

    scored = bundle.scored
    swir = stack.swir[scored]
    swir = swir[np.isfinite(swir)]
    report.swir_water_p50 = round(float(np.median(swir)), 4) if swir.size else None

    def usable(name: IndexName, values: np.ndarray) -> np.ndarray:
        return np.asarray(np.where(measurable(stack, name), values, np.nan)[scored])

    report.hazard_ci = hazard_interval(
        usable(IndexName.NDCI, compute_ndci(stack)),
        usable(IndexName.NDTI, compute_ndti(stack)),
        usable(IndexName.NDVI, compute_ndvi(stack)),
    )
    medians = {a.name: a.value for a in bundle.aggregates}
    report.chla_ug_l = chla_estimate(medians.get(IndexName.NDCI, float("nan")))

    if report.swir_water_p50 is not None and report.swir_water_p50 > GLINT_SWIR_P50_MAX:
        report.reasons.append(
            f"water reads bright in shortwave infrared (median {report.swir_water_p50:.3f} > "
            f"{GLINT_SWIR_P50_MAX}): sun glint, haze or a surface film"
        )
    # Same pixels and limit as the Earth Truth check dark_water_nir_p10 (app.science.invariants),
    # so the published reason and the physics check never disagree. All water pixels, not only the
    # scored ones: shoreline pixels mix in land and read brighter, so they sit in the upper tail,
    # and a 10th percentile reads the darkest water. Measured (MR 170): on the 20 reference
    # scenes the two masks differ by at most 0.0023 and no verdict changes; on 758 lab match-ups
    # they are the same.
    nir_check = inv.dark_water_nir(stack.nir, water_mask(stack))
    if not nir_check.passed:
        report.reasons.append(
            f"water reads bright in near-infrared (10th percentile {nir_check.value:.3f} > "
            f"{inv.DARK_NIR_P10_MAX}): haze, sun glint or sediment; the chlorophyll estimate "
            "is less reliable"
        )
    if cloud is not None and cloud > CLOUD_FRACTION_MAX:
        report.reasons.append(f"{cloud:.0%} of the area was under cloud and was not scored")
    if bundle.shoreline_only:
        report.reasons.append("every water pixel touches the shore, so land mixes into the signal")
    if report.hazard_ci and report.hazard_ci[1] - report.hazard_ci[0] > CI_WIDTH_MAX:
        width = (report.hazard_ci[1] - report.hazard_ci[0]) * 100
        report.reasons.append(f"the water is patchy: the score's 90 % range is {width:.0f} points")
    report.level = LEVELS[min(len(report.reasons), len(LEVELS) - 1)]
    return report
