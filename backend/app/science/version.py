"""The version of AquaLens's public science.

Every risk assessment records the science version that produced it. Bump this
only in a merge request that a human science reviewer approves, together with
re-baselined Earth Truth expectations (Semantic Versioning: MINOR when public
scores move, PATCH when outputs are unchanged, MAJOR when the score's meaning
changes). Past assessments made with an older version are restated by
:mod:`app.services.restatement`.

History:
    1.0.0  May 2026 release (lablab TechEx). Reflectance = DN / 10000.
    1.1.0  Oct 2026 (ships with release v1.1.0), three governed fixes:
           - subtract ESA BOA_ADD_OFFSET (-1000 DN) for baselines >= 04.00 (issue #1, MR 42, MR 46);
           - never score SCL cloud, cloud shadow or thin cirrus; refuse a scene with no clear
             pixel over the AOI (issue #3, MR 53, MR 54);
           - align the 20 m bands (B05, B11, SCL) to the 10 m grid by the affine transforms, not
             by array position (issue #5, MR 58, MR 59).
           - the hazard measures water quality only: chlorophyll on the WHO (2021) alert levels
             (12 and 24 µg/L, Mishra & Mishra 2012), raised by turbidity and floating biomass;
             the old "weak water signal" penalties are gone (confidence, not hazard);
           - NDWI is McFeeters' green/NIR open-water index (issue #4); indices are medians over
             water pixels that do not touch land; fewer than 50 clear water pixels is
             "insufficient" rather than a score;
           - confidence (cloud, glint, shoreline, a 90 % bootstrap interval) and an
             experimental chlorophyll-a estimate are reported with every assessment.
           - an index's median leaves out pixels where one of its own bands reads at or below
             zero (dark water under the BOA offset is clipped to 0, which makes the ratio exactly
             +1 or -1 whatever the water holds); the water test still uses those pixels (QA doc
             27, H5). On the 772 scored reference, NOAA and GLORIA cuts no level changes and no
             score moves by a point; the NDVI at Indus (Hyderabad) goes from -1.000 to -0.79 and
             at Simly from -0.90 to -0.82.
           - a failed dark-water near-infrared check (NIR p10 over the water above 0.03, the Earth
             Truth limit) is one more confidence reason; score and level are untouched (issue #12,
             MR 170). On 758 lab match-ups the 163 that fail it have larger chlorophyll errors
             (median |log10| 0.430 vs 0.288); 101 go from high to medium confidence and 62 from
             medium to low. Earth Truth: Nasser (glint) medium -> low.
           - the bloom extent (share of the scored water at or above WHO alert levels 1 and 2)
             and a per-pixel chlorophyll map are published with every assessment, from the same
             pixels and the same chlorophyll rule as the score; Earth Truth checks the shares on
             every reference scene (bloom_extent_consistent). No score moves: no version bump.
           During development these fixes were numbered 1.2.0 and 1.3.0, and the last one 1.2.0
           again; all are folded into 1.1.0, the one product and science version for the
           hackathon, and no 1.2.0 or 1.3.0 was ever published. Release v1.1.0 is cut again to
           include the last fix.
"""

from __future__ import annotations

SCIENCE_VERSION = "1.1.0"


def parse(version: str) -> tuple[int, int, int]:
    """``"1.2.3"`` → ``(1, 2, 3)``; raises ``ValueError`` on anything else."""
    major, minor, patch = (int(p) for p in version.split("."))
    return major, minor, patch


def is_older(version: str | None, than: str = SCIENCE_VERSION) -> bool:
    """True when ``version`` predates ``than`` (missing versions count as 1.0.0)."""
    return parse(version or "1.0.0") < parse(than)
