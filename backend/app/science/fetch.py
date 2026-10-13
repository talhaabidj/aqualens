"""Network layer: read the AOI windows of a Sentinel-2 L2A item as a SceneCut.

Only the pixels covering the AOI's bounding box are requested from each
Cloud-Optimized GeoTIFF (HTTP range reads), the seven bands are read
concurrently, and GDAL is configured for cloud COGs (no directory listing,
HTTP/2 multiplexing, merged range requests, a small in-process block cache).
Production does not use this reader yet; it is used to build the golden
reference scenes, and the benchmark job compares it with the production reader.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds

from app.science.scene import ALL_BANDS, KEPT_PROPERTIES, Grid, SceneCut

GDAL_CLOUD_ENV: dict[str, str] = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.TIF,.tiff",
    "GDAL_HTTP_MULTIPLEX": "YES",
    "GDAL_HTTP_VERSION": "2",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "VSI_CACHE": "TRUE",
    "VSI_CACHE_SIZE": "8000000",
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "0.5",
}


def geometry_bounds(geometry: dict[str, Any]) -> tuple[float, float, float, float]:
    """Lon/lat bounding box of a GeoJSON Polygon/MultiPolygon."""
    coords: list[tuple[float, float]] = []

    def walk(node: Any) -> None:
        if isinstance(node, list | tuple) and node and isinstance(node[0], int | float):
            coords.append((float(node[0]), float(node[1])))
        elif isinstance(node, list | tuple):
            for child in node:
                walk(child)

    walk(geometry["coordinates"])
    xs, ys = zip(*coords, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _read_window(
    href: str, bounds_lonlat: tuple[float, float, float, float]
) -> tuple[np.ndarray, Grid]:
    with rasterio.Env(**GDAL_CLOUD_ENV), rasterio.open(href) as src:
        left, bottom, right, top = transform_bounds(
            "EPSG:4326", src.crs, *bounds_lonlat, densify_pts=21
        )
        window = from_bounds(left, bottom, right, top, transform=src.transform)
        window = window.round_offsets(op="floor").round_lengths(op="ceil")
        window = window.intersection(Window(0, 0, src.width, src.height))
        data = src.read(1, window=window)
        grid = Grid(shape=data.shape, transform=src.window_transform(window), crs=src.crs)
        return data, grid


def fetch_cut(
    item: Any,
    geometry: dict[str, Any],
    *,
    bands: Iterable[str] = ALL_BANDS,
    reader: Callable[
        [str, tuple[float, float, float, float]], tuple[np.ndarray, Grid]
    ] = _read_window,
    max_workers: int = 7,
) -> SceneCut:
    """Read every band window concurrently and return the raw SceneCut.

    ``item`` is a *signed* pystac Item. ``reader`` is injectable so tests can
    run without network.
    """
    keys = tuple(bands)
    bounds = geometry_bounds(geometry)
    hrefs = [item.assets[k].href for k in keys]
    with ThreadPoolExecutor(max_workers=min(max_workers, len(keys))) as pool:
        results = list(pool.map(lambda href: reader(href, bounds), hrefs))
    dn = {k: r[0] for k, r in zip(keys, results, strict=True)}
    grids = {k: r[1] for k, r in zip(keys, results, strict=True)}
    props = {k: item.properties.get(k) for k in KEPT_PROPERTIES}
    if props.get("datetime") is None and getattr(item, "datetime", None) is not None:
        props["datetime"] = item.datetime.isoformat()
    return SceneCut(item_id=item.id, properties=props, geometry=geometry, dn=dn, grids=grids)
