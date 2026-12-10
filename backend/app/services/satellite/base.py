"""Satellite provider protocol and shared types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Protocol

import numpy as np


class SatelliteError(Exception):
    """Base class for satellite retrieval errors."""


class SceneNotFoundError(SatelliteError):
    """Raised when no usable scene is available for the given query."""


class NoClearViewError(SceneNotFoundError):
    """Raised when a scene has no clear pixel over the AOI (all cloud, shadow, cirrus or no data).

    ``provider_bytes`` (set by the reader) is what refusing the scene cost to read: the SCL window
    and its header. A refusal served from the cache carries none.

    Scoring such a scene would aggregate empty pixel sets into NaN, and the risk model clamps NaN
    to the top of every range: a fully clouded lake would read as high risk.
    """

    provider_bytes: int = 0


@dataclass(slots=True)
class BandStack:
    """A stack of Sentinel-2-compatible bands clipped to the AOI.

    Each array has the same 2-D shape ``(rows, cols)`` and represents
    surface reflectance scaled to ``[0, 1]``. The water/no-data mask
    flags pixels that should be ignored when computing indices.
    """

    blue: np.ndarray
    green: np.ndarray
    red: np.ndarray
    red_edge: np.ndarray
    nir: np.ndarray
    swir: np.ndarray
    valid_mask: np.ndarray
    aoi_pixels: int = 0
    """Pixels inside the AOI polygon with data (before the cloud mask); 0 when unknown."""
    cloud_pixels: int = 0
    """Of those, pixels removed as SCL cloud, cloud shadow or thin cirrus."""
    bounds_lonlat: tuple[float, float, float, float] | None = None
    """minx, miny, maxx, maxy (degrees) of the arrays' window, so a per-pixel map can be laid
    over a picture; None when the provider has no georeference (the sample provider)."""

    def shape(self) -> tuple[int, int]:
        return self.green.shape  # type: ignore[return-value]


@dataclass(slots=True)
class ImageryBundle:
    """The output of a successful satellite retrieval."""

    bands: BandStack
    scene_id: str
    capture_date: datetime
    cloud_cover: float
    provider: str
    thumbnail_url: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    provider_bytes: int = 0
    """Bytes decoded from the provider's files for this retrieval (an upper bound of the compressed
    transfer, plus one header read per file); 0 when the scene cut came from the cache."""


class SatelliteProvider(Protocol):
    """Discovers and reads imagery for an AOI."""

    name: str

    def fetch(
        self,
        *,
        geometry: dict[str, Any],
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
    ) -> ImageryBundle: ...

    def newest_scene_id(
        self,
        *,
        geometry: dict[str, Any],
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
    ) -> str | None:
        """The id of the newest catalogue scene ``fetch`` would consider for this window, or None
        when the provider has no catalogue to ask. A scene-level answer: ``fetch`` may still skip
        it for cloud over the area."""
        ...
