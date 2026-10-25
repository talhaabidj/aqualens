"""Sentinel-2 retrieval via Microsoft Planetary Computer STAC.

This provider queries the public Planetary Computer STAC API for the
``sentinel-2-l2a`` collection, picks the most recent low-cloud scene
that intersects the AOI, signs the asset URLs, and reads the relevant
bands as Cloud-Optimized GeoTIFFs clipped to the polygon.

No API key is required for STAC search or URL signing.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from typing import Any

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.features import geometry_mask, geometry_window
from rasterio.transform import array_bounds
from rasterio.warp import transform_bounds, transform_geom

from app.core.logging import get_logger
from app.green.coefficients import COG_HEADER_BYTES
from app.science.fetch import GDAL_CLOUD_ENV
from app.science.quality import CLOUDY
from app.science.scene import KEPT_PROPERTIES, Grid, SceneCut
from app.services.satellite.base import (
    BandStack,
    ImageryBundle,
    NoClearViewError,
    SatelliteError,
    SceneNotFoundError,
)

LOGGER = get_logger(__name__)

# Sentinel-2 L2A band keys on Planetary Computer.
BAND_KEYS = {
    "blue": "B02",
    "green": "B03",
    "red": "B04",
    "red_edge": "B05",
    "nir": "B08",
    "swir": "B11",
}

# Sentinel-2 L2A surface reflectance scale factor.
REFLECTANCE_SCALE = 10_000.0

# Sentinel-2 L2A no-data value.
NODATA_DN = 0

# Scene Classification Layer asset. Class numbers, not reflectance: it is deliberately not in
# BAND_KEYS, so the DN offset and the reflectance scale are never applied to it.
SCL_KEY = "SCL"

# SCL class numbers masked as cloud, cloud shadow or thin cirrus (see app.science.quality).
_CLOUDY_SCL = np.array([int(c) for c in CLOUDY], dtype=np.int64)

# Radiometric offset (STAC ``raster:bands`` offset / ESA BOA_ADD_OFFSET) that ESA applies to
# L2A digital numbers from processing baseline 04.00 onwards: reflectance = (DN - 1000) / 10000.
BOA_ADD_OFFSET_DN = -1000.0

# First ESA processing baseline (major, minor) whose DNs carry BOA_ADD_OFFSET_DN.
OFFSET_FIRST_BASELINE = (4, 0)

SEARCH_TTL_S = 3600.0
SEARCH_CACHE_SIZE = 128
CUT_CACHE_BYTES = 256 * 2**20  # raw band windows kept per instance (uint16: ~0.2 MB per km2)

_BASELINE_RE = re.compile(r"(\d{2})\.(\d{2})")

# Largest affine shear term still treated as zero (grid axis-aligned).
_GRID_SHEAR_EPS = 1e-9


class CutCache:
    """Scene cuts by content address: SHA-256 of (STAC item id, AOI geometry).

    A Sentinel-2 item id names one immutable product (a reprocessed scene gets a new id), so the
    same id and AOI always give the same raw DNs. Re-assessing a lake, or several people assessing
    it, then reads no imagery at all: the cut is converted again in memory. "No clear view"
    answers are kept too, so a cloudy scene is not re-read only to be skipped again. Least recently
    used entries go first once ``max_bytes`` is exceeded. O(1) per get and put; thread-safe.
    """

    def __init__(self, max_bytes: int = CUT_CACHE_BYTES) -> None:
        self.max_bytes = max_bytes
        self._entries: OrderedDict[str, tuple[int, SceneCut | NoClearViewError]] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(item_id: str, geometry: dict[str, Any]) -> str:
        blob = json.dumps([item_id, geometry], sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, key: str) -> SceneCut | NoClearViewError | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self.misses += 1
                return None
            self._entries.move_to_end(key)
            self.hits += 1
            return entry[1]

    def put(self, key: str, value: SceneCut | NoClearViewError) -> None:
        size = (
            1024
            if isinstance(value, NoClearViewError)
            else sum(a.nbytes for a in value.dn.values())
        )
        if size > self.max_bytes:
            return
        with self._lock:
            old = self._entries.pop(key, None)
            if old is not None:
                self._bytes -= old[0]
            self._entries[key] = (size, value)
            self._bytes += size
            while self._bytes > self.max_bytes:
                _, (dropped, _) = self._entries.popitem(last=False)
                self._bytes -= dropped


class PlanetaryComputerProvider:
    """Real Sentinel-2 imagery via Microsoft Planetary Computer."""

    name = "microsoft-planetary-computer"

    def __init__(self, stac_url: str) -> None:
        self._stac_url = stac_url
        self._client: Client | None = None
        # (geometry, window, cloud) -> (time, unsigned items). Re-assessing a lake, or several
        # people assessing it, repeats the same search; new scenes arrive every few days, so an
        # hour is safe. Items are signed afresh on every use (signed URLs expire).
        self._searches: dict[str, tuple[float, list[Any]]] = {}
        self._searches_lock = threading.Lock()  # assessments call fetch from several threads
        self._cuts = CutCache()

    def _read_bands_cached(self, item: Any, geometry: dict[str, Any]) -> tuple[BandStack, int]:
        """:func:`read_cut` through the content-addressed :class:`CutCache`, and the bytes the
        provider's files cost this time (0 on a cache hit: nothing was read)."""
        key = CutCache.key(item.id, geometry)
        hit = self._cuts.get(key)
        if isinstance(hit, NoClearViewError):
            raise NoClearViewError(str(hit))  # a fresh instance: no shared traceback
        if hit is None:
            try:
                hit = read_cut(item, geometry)
            except NoClearViewError as exc:
                # Keep only the message: the live exception's traceback holds the scene arrays. The
                # cached refusal costs nothing to serve again, so it carries no bytes.
                self._cuts.put(key, NoClearViewError(str(exc)))
                raise
            self._cuts.put(key, hit)
            read_bytes = int(getattr(hit, "meta", {}).get("provider_bytes", 0))
            try:
                return bandstack_from_cut(hit), read_bytes
            except NoClearViewError as exc:
                # Every band was read before the conversion found no clear pixel: that cost is real.
                exc.provider_bytes = read_bytes
                raise
        LOGGER.info("Scene id=%s served from the cut cache (no imagery read)", item.id)
        return bandstack_from_cut(hit), 0

    def _search(
        self, geometry: dict[str, Any], date_range: str, max_cloud_cover: float
    ) -> list[Any]:
        key = json.dumps([geometry, date_range, max_cloud_cover], sort_keys=True)
        with self._searches_lock:
            hit = self._searches.get(key)
        if hit and time.monotonic() - hit[0] < SEARCH_TTL_S:
            return hit[1]
        items = list(
            self._client_lazy()
            .search(
                collections=["sentinel-2-l2a"],
                intersects=geometry,
                datetime=date_range,
                query={"eo:cloud_cover": {"lt": max_cloud_cover}},
                sortby=[{"field": "properties.datetime", "direction": "desc"}],
                limit=10,
            )
            .items()
        )
        with self._searches_lock:
            self._searches.pop(key, None)
            while len(self._searches) >= SEARCH_CACHE_SIZE:
                self._searches.pop(next(iter(self._searches)))
            self._searches[key] = (time.monotonic(), items)
        return items

    def _client_lazy(self) -> Client:
        if self._client is None:
            self._client = Client.open(self._stac_url)
        return self._client

    def newest_scene_id(
        self,
        *,
        geometry: dict[str, Any],
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
    ) -> str | None:
        """The newest scene the catalogue offers for this window (the first ``fetch`` would try);
        one cached STAC search, no band read."""
        items = self._search(
            geometry, f"{start_date.isoformat()}/{end_date.isoformat()}", max_cloud_cover
        )
        return str(items[0].id) if items else None

    def fetch(
        self,
        *,
        geometry: dict[str, Any],
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
    ) -> ImageryBundle:
        date_range = f"{start_date.isoformat()}/{end_date.isoformat()}"
        LOGGER.info(
            "Planetary Computer search: collection=sentinel-2-l2a window=%s cloud<%.1f",
            date_range,
            max_cloud_cover,
        )

        items = self._search(geometry, date_range, max_cloud_cover)
        if not items:
            raise SceneNotFoundError(
                f"No Sentinel-2 L2A scene with cloud<{max_cloud_cover}% intersects the AOI "
                f"in {date_range}."
            )

        # Scene-level cloud cover says nothing about this AOI: take the newest scene that has a
        # clear view of it, and never score one that has none (NoClearViewError).
        signed, stack, provider_bytes = None, None, 0
        for item in items:
            candidate = planetary_computer.sign(item)
            try:
                stack, read_bytes = self._read_bands_cached(candidate, geometry)
                provider_bytes += read_bytes
            except NoClearViewError as exc:
                # A refused scene still cost its SCL read; the receipt counts it.
                provider_bytes += getattr(exc, "provider_bytes", 0)
                LOGGER.info("Skipping scene id=%s: %s", candidate.id, exc)
                continue
            except Exception as exc:  # pragma: no cover - exercised via integration
                raise SatelliteError(f"failed to read scene bands: {exc}") from exc
            signed = candidate
            break
        if signed is None or stack is None:
            raise SceneNotFoundError(
                f"Every Sentinel-2 L2A scene with cloud<{max_cloud_cover}% in {date_range} "
                f"({len(items)} checked) is covered by cloud over this area."
            )
        LOGGER.info(
            "Selected scene id=%s captured=%s cloud=%.2f",
            signed.id,
            signed.datetime,
            signed.properties.get("eo:cloud_cover", float("nan")),
        )

        capture_dt: datetime = signed.datetime or datetime.fromisoformat(
            signed.properties["datetime"].replace("Z", "+00:00")
        )

        return ImageryBundle(
            bands=stack,
            scene_id=signed.id,
            capture_date=capture_dt,
            cloud_cover=float(signed.properties.get("eo:cloud_cover", 0.0)),
            provider=self.name,
            thumbnail_url=(
                signed.assets["rendered_preview"].href
                if "rendered_preview" in signed.assets
                else None
            ),
            metadata={
                "platform": signed.properties.get("platform"),
                "instruments": signed.properties.get("instruments"),
                "mgrs_tile": signed.properties.get("s2:mgrs_tile"),
                "datetime": capture_dt.isoformat(),
                "stac_id": signed.id,
            },
            provider_bytes=provider_bytes,
        )


def _read_bands(item: Any, geometry: dict[str, Any]) -> BandStack:
    """Read the AOI windows (:func:`read_cut`) and convert them (:func:`bandstack_from_cut`)."""
    return bandstack_from_cut(read_cut(item, geometry))


def _read_band(href: str, geometry: dict[str, Any]) -> tuple[np.ndarray, Grid, dict[str, Any]]:
    """One band's AOI window as raw DNs, its grid, and the AOI in the band's CRS.

    The crop window is the one ``rasterio.mask.mask(crop=True)`` uses. GDAL is configured for
    cloud-optimised GeoTIFFs (no directory listing, HTTP/2 multiplexing, merged range requests),
    so only the AOI's blocks are fetched.
    """
    with rasterio.Env(**GDAL_CLOUD_ENV), rasterio.open(href) as src:
        geom_in_band_crs = transform_geom("EPSG:4326", src.crs, geometry)
        window = geometry_window(src, [geom_in_band_crs])
        data = src.read(1, window=window)
        grid = Grid(shape=data.shape, transform=src.window_transform(window), crs=src.crs)
        return data, grid, geom_in_band_crs


def read_cut(item: Any, geometry: dict[str, Any]) -> SceneCut:
    """Read the AOI windows of a scene as raw DNs (a :class:`SceneCut`).

    The Scene Classification Layer (``SCL``) is read first: a scene with no clear SCL pixel over
    the AOI raises :class:`NoClearViewError` after one small read. The six reflectance bands are
    then read concurrently (I/O-bound range requests, so threads overlap the network latency;
    wall time is about the slowest band instead of the sum). The Earth Truth suite feeds stored
    SceneCuts through :func:`bandstack_from_cut`, so the science it checks is exactly the science
    production runs.
    """
    dn: dict[str, np.ndarray] = {}
    grids: dict[str, Grid] = {}
    scl, scl_grid, geom = _read_band(item.assets[SCL_KEY].href, geometry)
    if not _has_clear_view(scl, scl_grid, geom):
        error = NoClearViewError(
            f"scene {item.id}: the SCL shows no clear pixel over the AOI "
            "(cloud, shadow, cirrus or no data)"
        )
        # The SCL window and its header were read before the scene was refused: that cost is real.
        error.provider_bytes = scl.nbytes + COG_HEADER_BYTES
        raise error
    dn[SCL_KEY], grids[SCL_KEY] = scl, scl_grid
    keys = list(BAND_KEYS.values())
    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        reads = pool.map(lambda key: _read_band(item.assets[key].href, geometry), keys)
        for key, (data, grid, _) in zip(keys, reads, strict=True):
            dn[key], grids[key] = data, grid
    props = {k: item.properties.get(k) for k in KEPT_PROPERTIES}
    # What the provider's files cost to read: the decoded windows bound the compressed transfer
    # from above (COGs are deflate-compressed), plus the header GDAL reads to find the blocks.
    provider_bytes = sum(a.nbytes for a in dn.values()) + len(dn) * COG_HEADER_BYTES
    return SceneCut(
        item_id=item.id,
        properties=props,
        geometry=geometry,
        dn=dn,
        grids=grids,
        meta={"provider_bytes": provider_bytes},
    )


def _has_clear_view(scl: np.ndarray, grid: Grid, geom: dict[str, Any]) -> bool:
    """True when at least one SCL pixel inside the AOI is neither no-data nor cloudy. O(n)."""
    inside = ~geometry_mask([geom], out_shape=grid.shape, transform=grid.transform)
    return bool((inside & (scl != NODATA_DN) & ~np.isin(scl, _CLOUDY_SCL)).any())


def boa_add_offset_dn(properties: dict[str, Any]) -> float:
    """Return the DN offset to add before scaling, from ``s2:processing_baseline``.

    From ESA processing baseline 04.00 the L2A bottom-of-atmosphere reflectance is
    encoded as ``DN = 10000 * rho + 1000`` (BOA_ADD_OFFSET = -1000), so the offset
    is ``-1000`` DN, i.e. 0.1 in reflectance. Older baselines (e.g. 02.12, 03.00)
    have no offset. Leaving it out makes dark water read about 0.1 too bright in
    NIR and SWIR, where open water should be close to zero.

    The baseline is compared as a numeric ``(major, minor)`` tuple, not as a string.
    A missing or unparseable baseline raises :class:`SatelliteError`: silently
    skipping the offset would reintroduce a systematic 0.1 bias.

    Complexity: O(1).
    """
    baseline = properties.get("s2:processing_baseline")
    match = _BASELINE_RE.fullmatch(baseline) if isinstance(baseline, str) else None
    if match is None:
        raise SatelliteError(
            f"missing or unparseable s2:processing_baseline {baseline!r}; "
            "cannot decide whether the BOA reflectance offset applies"
        )
    version = (int(match.group(1)), int(match.group(2)))
    return BOA_ADD_OFFSET_DN if version >= OFFSET_FIRST_BASELINE else 0.0


def align_to_grid(arr: np.ndarray, src: Grid, dst: Grid, fill: Any) -> np.ndarray:
    """Resample ``arr`` (on grid ``src``) onto grid ``dst``, nearest neighbour, by the transforms.

    Sentinel-2 L2A delivers B02, B03, B04 and B08 on a 10 m grid and B05, B11 and the Scene
    Classification Layer on a 20 m grid. :func:`read_cut` crops each band with its own window, so
    the 20 m window can start 10 m before or after the 10 m window. The 20 m value that belongs
    to a 10 m pixel is therefore the one in the 20 m cell that *contains the 10 m pixel's
    centre*, found from the two affine transforms. Pairing by array position instead (an
    index ramp such as ``np.linspace``) ignores the origin offset and is not an exact 2x
    replication, so bands were combined with a neighbouring ground cell (issue #5).

    For destination row ``i`` and column ``j`` the pixel centre is at
    ``x = dst.c + (j + 0.5) * dst.a`` and ``y = dst.f + (i + 0.5) * dst.e``. It falls in source
    column ``floor((x - src.c) / src.a)`` and row ``floor((y - src.f) / src.e)``. ``floor`` (not
    truncation) is required: a centre west or north of the source window gives a negative
    fractional index, which must be out of the window, not cell 0.

    Destination pixels whose centre lies outside the source window get ``fill``: ``np.nan`` for
    reflectance, ``True`` (outside the AOI) for a mask, ``0`` (no data) for the SCL. The dtype of
    ``arr`` is preserved, including ``bool``.

    Raises :class:`SatelliteError` if the CRSs differ, either grid is rotated or sheared, or
    ``arr.shape`` does not match ``src.shape``. Reprojection is never attempted: a different CRS
    would need resampling, not an index lookup.

    Complexity: O(rows + cols) for the index vectors, O(n) for the gather, n = destination pixels.
    """
    if src.crs != dst.crs:
        raise SatelliteError(f"cannot align grids in different CRS: {src.crs} vs {dst.crs}")
    for name, grid in (("source", src), ("destination", dst)):
        t = grid.transform
        if abs(t.b) > _GRID_SHEAR_EPS or abs(t.d) > _GRID_SHEAR_EPS or t.a == 0 or t.e == 0:
            raise SatelliteError(f"cannot align a rotated or degenerate {name} grid: {t}")
    if tuple(arr.shape) != tuple(src.shape):
        raise SatelliteError(f"array shape {arr.shape} does not match its grid {src.shape}")

    rows_n, cols_n = dst.shape
    x = dst.transform.c + (np.arange(cols_n) + 0.5) * dst.transform.a
    y = dst.transform.f + (np.arange(rows_n) + 0.5) * dst.transform.e
    cols = np.floor((x - src.transform.c) / src.transform.a).astype(np.int64)
    rows = np.floor((y - src.transform.f) / src.transform.e).astype(np.int64)
    row_ok = (rows >= 0) & (rows < src.shape[0])
    col_ok = (cols >= 0) & (cols < src.shape[1])

    out = np.full(dst.shape, fill, dtype=arr.dtype)
    out[np.ix_(np.flatnonzero(row_ok), np.flatnonzero(col_ok))] = arr[
        np.ix_(rows[row_ok], cols[col_ok])
    ]
    return out


def bandstack_from_cut(cut: SceneCut) -> BandStack:
    """Convert raw DN windows to the reflectance stack the indices use.

    Each band is converted as ``rho = max(DN + offset, 0) / 10 000``, where the
    offset is ``-1000`` for ESA processing baselines >= 04.00 and 0 before that
    (:func:`boa_add_offset_dn`). The result is clipped at 0, matching the
    pre-04.00 encoding and Planetary Computer's harmonisation. Pixels outside
    the AOI polygon or equal to the no-data value are masked on the raw DN
    (before the offset, so no-data is never shifted into a valid-looking
    value), every band is aligned to the finest grid (``cut.target_grid``) by
    :func:`align_to_grid`, and only then the combined validity mask is built.
    Sentinel-2 bands have mixed native resolutions (B02/B03/B04/B08 at 10 m,
    B05/B11 at 20 m), so they must be aligned before any element-wise combine.
    A 10 m pixel with no 20 m cell (at a window edge) is invalid.

    Cloud is not water. Cloud is bright and spectrally flat, so the sign test of
    NDWI and MNDWI in :func:`app.services.indices.water_mask` can pass it, and it
    would then be scored as lake. ESA's Sen2Cor Scene Classification Layer labels
    those pixels, so every pixel whose SCL class is cloud shadow (3), cloud medium
    (8), cloud high (9) or thin cirrus (10) (:data:`app.science.quality.CLOUDY`) is
    set to NaN in *every* band, and so leaves ``valid_mask``. NaN in all bands, not
    only in the mask, because :func:`app.services.indices.aggregate_index` falls
    back to all finite pixels when the water mask is empty, and that fallback must
    never reach cloud. The 20 m SCL is aligned to the 10 m grid by the same
    transform-based nearest neighbour as the 20 m reflectance bands, so a cloud
    edge removes exactly the 10 m pixels that take B05 and B11 from that cell. A
    cut without SCL logs a warning and is converted as before. A cut with no clear
    pixel left raises :class:`NoClearViewError` rather than returning an all-NaN
    stack.

    Complexity: O(n) in the number of pixels per band (``np.isin`` against a
    constant four-element set is O(n)).
    """
    offset_dn = boa_add_offset_dn(cut.properties)
    raw: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for friendly, asset_key in BAND_KEYS.items():
        if asset_key not in cut.dn:
            raise SatelliteError(f"scene cut is missing band {asset_key}")
        grid = cut.grids[asset_key]
        geom = transform_geom("EPSG:4326", grid.crs, cut.geometry)
        outside = geometry_mask([geom], out_shape=grid.shape, transform=grid.transform)
        dn = cut.dn[asset_key]
        mask = outside | (dn == NODATA_DN)
        data = np.maximum(dn.astype(np.float32) + np.float32(offset_dn), 0.0) / REFLECTANCE_SCALE
        raw[friendly] = (data, mask)

    # Align everything to the finest grid available (10 m for Sentinel-2) by the transforms.
    target = cut.target_grid

    aligned: dict[str, np.ndarray] = {}
    masks: dict[str, np.ndarray] = {}
    for friendly, (data, mask) in raw.items():
        grid = cut.grids[BAND_KEYS[friendly]]
        data = align_to_grid(data, grid, target, np.nan)
        mask = align_to_grid(mask, grid, target, True)
        aligned[friendly] = np.where(mask, np.nan, data)
        masks[friendly] = mask

    # AOI pixels with data in every band, before cloud is removed (for the cloud share).
    has_data = np.ones(target.shape, dtype=bool)
    for mask in masks.values():
        has_data &= ~mask
    cloud = np.zeros(target.shape, dtype=bool)
    if SCL_KEY in cut.dn:
        scl = align_to_grid(cut.dn[SCL_KEY], cut.grids[SCL_KEY], target, NODATA_DN)
        cloud = np.isin(scl, _CLOUDY_SCL)
        for friendly in aligned:
            aligned[friendly] = np.where(cloud, np.nan, aligned[friendly])
    else:
        LOGGER.warning(
            "scene cut %s has no SCL band: cloud, shadow and cirrus pixels are not masked",
            cut.item_id,
        )

    valid_mask = np.ones(target.shape, dtype=bool)
    for friendly, mask in masks.items():
        valid_mask = valid_mask & (~mask) & np.isfinite(aligned[friendly])
    if not valid_mask.any():
        raise NoClearViewError(
            f"scene {cut.item_id} has no clear pixel over the AOI (cloud, shadow, cirrus or no data)"
        )

    return BandStack(
        blue=aligned["blue"],
        green=aligned["green"],
        red=aligned["red"],
        red_edge=aligned["red_edge"],
        nir=aligned["nir"],
        swir=aligned["swir"],
        valid_mask=valid_mask,
        aoi_pixels=int(np.count_nonzero(has_data)),
        cloud_pixels=int(np.count_nonzero(has_data & cloud)),
        bounds_lonlat=window_bounds_lonlat(target),
    )


def window_bounds_lonlat(grid: Grid) -> tuple[float, float, float, float] | None:
    """The window's lon/lat bounds (minx, miny, maxx, maxy), so a per-pixel map can be laid over a
    picture. The window is a rectangle in the scene's UTM grid; its lon/lat outline is very nearly
    one at these sizes (a few kilometres). None when the grid cannot be transformed."""
    try:
        rows, cols = grid.shape
        west, south, east, north = array_bounds(rows, cols, grid.transform)
        return tuple(  # type: ignore[return-value]
            round(float(v), 6)
            for v in transform_bounds(grid.crs, "EPSG:4326", west, south, east, north)
        )
    except Exception:
        LOGGER.warning("could not transform the window bounds of %s to lon/lat", grid.crs)
        return None
