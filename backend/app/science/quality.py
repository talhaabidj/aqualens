"""Sentinel-2 L2A Scene Classification Layer (SCL) classes and the cloud set AquaLens masks.

The SCL is produced by ESA's Sen2Cor processor and delivered with every L2A scene as the ``SCL``
asset (20 m, one class number per pixel). Cloud is bright and spectrally flat, not water, yet the
water test in :mod:`app.services.indices` only compares the signs of NDWI and MNDWI, so thin or
partly filled cloud pixels can pass it. Pixels that Sen2Cor itself labels as cloud, cloud shadow or
thin cirrus are therefore removed before any index is computed.

:data:`CLOUDY` is the set already used by :mod:`app.science.noaa` (match-up screening) and by
:mod:`app.science.golden` (AOI cloud share of the cloud reference scene): classes 3, 8, 9 and 10.
Other classes (for example 2 dark area, 7 unclassified, 11 snow/ice) are deliberately not masked
here; that would be a separate, evidenced decision.
"""

from __future__ import annotations

from enum import IntEnum


class SCL(IntEnum):
    """Sen2Cor scene classification values of the Sentinel-2 L2A ``SCL`` band."""

    NO_DATA = 0
    SATURATED = 1
    DARK_AREA = 2
    CLOUD_SHADOW = 3
    VEGETATION = 4
    NOT_VEGETATED = 5
    WATER = 6
    UNCLASSIFIED = 7
    CLOUD_MEDIUM = 8
    CLOUD_HIGH = 9
    THIN_CIRRUS = 10
    SNOW_ICE = 11


# Cloud shadow, cloud (medium and high probability) and thin cirrus.
CLOUDY: tuple[SCL, ...] = (SCL.CLOUD_SHADOW, SCL.CLOUD_MEDIUM, SCL.CLOUD_HIGH, SCL.THIN_CIRRUS)
