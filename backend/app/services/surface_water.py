"""Snap a tapped point to the outline of the water body it belongs to.

Source: JRC Global Surface Water v1.3 (Pekel et al., 2016, *Nature* 540:418-422), the
``occurrence`` layer: for every 30 m pixel, the percentage of valid Landsat observations
1984-2020 in which it was water (0-100; 255 = no data). Served as cloud-optimised GeoTIFF
tiles (10 deg x 10 deg, EPSG:4326, 0.00025 deg pixels) by Microsoft Planetary Computer; no key.

Algorithm (all steps O(P) in the window's pixel count P, vectorised or in GDAL's C code):

1. read one window of the occurrence layer around the tap, sized by ``max_side_km`` and
   ``max_distance_m`` (a few hundred pixels per side), merging tiles across a 10 deg seam;
2. threshold at ``threshold`` % occurrence (default 50: water at least half the time);
3. erode by ``erode_px`` pixels (default 1 = ~30 m) so the AOI stays off the shoreline,
   where land adjacency contaminates water-leaving reflectance; small ponds that vanish
   under erosion fall back to the uneroded mask;
4. polygonise the connected water regions (8-connectivity, ``rasterio.features.shapes``);
5. pick the region under the tap, else the nearest one within ``max_distance_m``
   (exact distance in a local azimuthal-equidistant projection);
6. clip to a ``max_side_km`` square around the tap so very large lakes yield a monitorable
   AOI, simplify (topology-preserving, half a pixel), drop sub-pixel holes, cap vertices;
7. report the geodesic area and the share of permanent water (occurrence >= 90 %).

The occurrence record is static, so results are cached per (rounded) tap and parameters.
"""

from __future__ import annotations

import math
import re
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx
import numpy as np
import planetary_computer
import rasterio
from affine import Affine
from pyproj import Geod, Transformer
from pystac_client import Client
from rasterio.features import geometry_mask, shapes
from rasterio.merge import merge
from shapely import ops
from shapely.geometry import MultiPolygon, Point, Polygon, box, mapping, shape

from app.core.config import get_settings
from app.core.logging import get_logger
from app.science.fetch import GDAL_CLOUD_ENV
from app.services import osm_water, place_names
from app.utils.geo import MIN_AREA_KM2, reproject

COLLECTION = "jrc-gsw"
ASSET = "occurrence"
NODATA = 255
PERMANENT_OCCURRENCE = 90
# OpenStreetMap outlines are tidied as if on a ~10 m grid (a Sentinel-2 pixel): 0.0001 degree.
OSM_TIDY_DEG = 0.0001
LOGGER = get_logger(__name__)
ATTRIBUTION = (
    "Water outline: JRC Global Surface Water v1.3 (EC JRC / Google; Pekel et al., 2016), "
    "via Microsoft Planetary Computer"
)

_GEOD = Geod(ellps="WGS84")
_M_PER_DEG_LAT = 110_574.0
_M_PER_DEG_LON_EQUATOR = 111_320.0


@dataclass(frozen=True, slots=True)
class SnapParams:
    threshold: int = 50
    max_distance_m: float = 1_000.0
    max_side_km: float = 6.0
    erode_px: int = 1
    max_vertices: int = 1_500


@dataclass(frozen=True, slots=True)
class SnapResult:
    geometry: dict[str, Any]
    area_km2: float
    permanent_fraction: float | None  # JRC only: OpenStreetMap does not say how often it is wet
    distance_m: float
    clipped: bool
    eroded: bool
    threshold: int | None  # JRC occurrence threshold; None for an OpenStreetMap outline
    source_items: tuple[str, ...]
    attribution: str = ATTRIBUTION
    source: str = "jrc_gsw"  # or "osm"


class NoSurfaceWaterError(LookupError):
    """No mapped surface water within the search distance of the tap."""


# --------------------------------------------------------------------------------------------
# Pure geometry on an occurrence array (unit-tested without the network)


def window_bounds(lon: float, lat: float, params: SnapParams) -> tuple[float, float, float, float]:
    """Lon/lat box that contains the clip square plus the snap search distance."""
    half_m = params.max_side_km * 500.0 + params.max_distance_m
    dlat = half_m / _M_PER_DEG_LAT
    dlon = half_m / (_M_PER_DEG_LON_EQUATOR * max(math.cos(math.radians(lat)), 0.05))
    return lon - dlon, lat - dlat, lon + dlon, lat + dlat


def erode(mask: np.ndarray, iterations: int) -> np.ndarray:
    """Binary erosion with a 3x3 cross; pixels outside the array count as non-water."""
    out = mask.copy()
    for _ in range(iterations):
        padded = np.pad(out, 1, constant_values=False)
        out = (
            padded[1:-1, 1:-1]
            & padded[:-2, 1:-1]
            & padded[2:, 1:-1]
            & padded[1:-1, :-2]
            & padded[1:-1, 2:]
        )
    return out


def _local_metric(lon: float, lat: float) -> Transformer:
    return Transformer.from_crs(
        "EPSG:4326", f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m", always_xy=True
    )


def _nearest_region(
    regions: list[Polygon], tap: Point, max_distance_m: float, to_metric: Transformer
) -> tuple[Polygon, float] | None:
    for region in regions:
        if region.covers(tap):
            return region, 0.0
    # Cheap degree-space prefilter, then exact metres for the survivors.
    max_deg = max_distance_m / (_M_PER_DEG_LON_EQUATOR * max(math.cos(math.radians(tap.y)), 0.05))
    candidates = [r for r in regions if r.distance(tap) <= max_deg * 1.5]
    best: tuple[Polygon, float] | None = None
    tap_m = Point(0.0, 0.0)
    for region in candidates:
        d = reproject(to_metric, region).distance(tap_m)
        if d <= max_distance_m and (best is None or d < best[1]):
            best = (region, d)
    return best


def _approx_area_km2(region: Polygon, lat: float) -> float:
    """Area of a lon/lat polygon from its degree area at ``lat`` (enough to drop slivers). O(1)."""
    m_per_deg_lon = _M_PER_DEG_LON_EQUATOR * max(math.cos(math.radians(lat)), 0.05)
    return region.area * m_per_deg_lon * _M_PER_DEG_LON_EQUATOR / 1e6


def _regions(mask: np.ndarray, transform: Affine) -> list[Polygon]:
    if not mask.any():
        return []
    return [
        shape(geom)
        for geom, _ in shapes(mask.astype(np.uint8), mask=mask, transform=transform, connectivity=8)
    ]


def _clip_square(lon: float, lat: float, side_km: float) -> Polygon:
    half = side_km * 500.0
    dlat = half / _M_PER_DEG_LAT
    dlon = half / (_M_PER_DEG_LON_EQUATOR * max(math.cos(math.radians(lat)), 0.05))
    return box(lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def _piece_at(geom: Polygon | MultiPolygon, tap: Point) -> Polygon:
    if isinstance(geom, Polygon):
        return geom
    parts = list(geom.geoms)
    for part in parts:
        if part.covers(tap):
            return part
    return min(parts, key=lambda p: p.distance(tap))


def _tidy(poly: Polygon, pixel_deg: float, max_vertices: int) -> Polygon:
    min_hole = 4 * pixel_deg * pixel_deg
    poly = Polygon(poly.exterior, [r for r in poly.interiors if Polygon(r).area >= min_hole])
    tolerance = pixel_deg / 2
    simple = poly.simplify(tolerance, preserve_topology=True)
    while _vertex_count(simple) > max_vertices:
        tolerance *= 2
        simple = poly.simplify(tolerance, preserve_topology=True)
    return simple if isinstance(simple, Polygon) and not simple.is_empty else poly


def _vertex_count(poly: Polygon) -> int:
    return len(poly.exterior.coords) + sum(len(r.coords) for r in poly.interiors)


def _rounded(poly: Polygon, ndigits: int = 6) -> dict[str, Any]:
    geo = mapping(poly)
    return {
        "type": "Polygon",
        "coordinates": [
            [[round(x, ndigits), round(y, ndigits)] for x, y, *_ in ring]
            for ring in geo["coordinates"]
        ],
    }


def snap_from_occurrence(
    occurrence: np.ndarray,
    transform: Affine,
    lon: float,
    lat: float,
    params: SnapParams = SnapParams(),
    source_items: tuple[str, ...] = (),
) -> SnapResult:
    """Snap ``(lon, lat)`` to a water outline on an occurrence window. Raises NoSurfaceWaterError."""
    valid = occurrence != NODATA
    water = valid & (occurrence >= params.threshold)
    tap = Point(lon, lat)
    to_metric = _local_metric(lon, lat)

    picked: tuple[Polygon, float] | None = None
    eroded = False
    masks = [(erode(water, params.erode_px), True)] if params.erode_px > 0 else []
    for mask, is_eroded in [*masks, (water, False)]:
        regions = [r for r in _regions(mask, transform) if _approx_area_km2(r, lat) >= MIN_AREA_KM2]
        picked = _nearest_region(regions, tap, params.max_distance_m, to_metric)
        if picked is not None:
            eroded = is_eroded
            break
    if picked is None:
        raise NoSurfaceWaterError(
            f"no surface water (occurrence >= {params.threshold} %) within "
            f"{params.max_distance_m:.0f} m of {lat:.5f}, {lon:.5f}"
        )

    region, distance_m = picked
    # Anchor the clip square on the tap, or on the region's nearest point when the tap is on
    # land, so the square always holds water. The read window covers either square.
    anchor = tap if distance_m == 0 else ops.nearest_points(region, tap)[0]
    square = _clip_square(anchor.x, anchor.y, params.max_side_km)
    clipped = not square.covers(region)
    if clipped:
        region = _piece_at(region.intersection(square), anchor)

    pixel_deg = abs(transform.a)
    poly = _tidy(region, pixel_deg, params.max_vertices)

    inside = geometry_mask([poly], out_shape=water.shape, transform=transform, invert=True) & water
    permanent = float((occurrence[inside] >= PERMANENT_OCCURRENCE).mean()) if inside.any() else 0.0
    area_m2, _ = _GEOD.geometry_area_perimeter(poly)
    if abs(area_m2) / 1e6 < MIN_AREA_KM2:  # tidying (30 m back from the shore) can shrink a pond
        raise NoSurfaceWaterError(
            f"only a patch of water smaller than {MIN_AREA_KM2 * 1e6:,.0f} m² near "
            f"{lat:.5f}, {lon:.5f}; too small to assess"
        )

    return SnapResult(
        geometry=_rounded(poly),
        area_km2=round(abs(area_m2) / 1e6, 4),
        permanent_fraction=round(permanent, 3),
        distance_m=round(distance_m, 1),
        clipped=clipped,
        eroded=eroded,
        threshold=params.threshold,
        source_items=source_items,
    )


# --------------------------------------------------------------------------------------------
# Data access


@lru_cache(maxsize=1)
def _catalog() -> Client:
    return Client.open(get_settings().pc_stac_url)


@lru_cache(maxsize=256)
def _tile_hrefs(tile_key: tuple[int, int, int, int]) -> tuple[tuple[str, str], ...]:
    """Unsigned (item id, occurrence href) pairs for the 10 deg tiles covering ``tile_key``."""
    items = _catalog().search(collections=[COLLECTION], bbox=list(tile_key)).items()
    return tuple((item.id, item.assets[ASSET].href) for item in items)


def read_occurrence(
    bounds: tuple[float, float, float, float],
) -> tuple[np.ndarray, Affine, tuple[str, ...]]:
    """Occurrence window covering ``bounds`` (lon/lat), mosaicked across tile seams."""
    # Tiles are static and 10 deg wide: key the item lookup on the 10 deg-aligned envelope.
    tile_key = (
        math.floor(bounds[0] / 10) * 10,
        math.floor(bounds[1] / 10) * 10,
        math.ceil(bounds[2] / 10) * 10,
        math.ceil(bounds[3] / 10) * 10,
    )
    tiles = [
        (item_id, href)
        for item_id, href in _tile_hrefs(tile_key)
        if _intersects_tile(item_id, bounds)
    ]
    if not tiles:
        raise NoSurfaceWaterError("no JRC Global Surface Water tile covers this location")
    with rasterio.Env(**GDAL_CLOUD_ENV):
        sources = [rasterio.open(planetary_computer.sign(href)) for _, href in tiles]
        try:
            data, transform = merge(sources, bounds=bounds, nodata=NODATA)
        finally:
            for src in sources:
                src.close()
    return data[0], transform, tuple(item_id for item_id, _ in tiles)


_TILE_ID = re.compile(r"^(\d+)([EW])_(\d+)([NS])")


def _intersects_tile(item_id: str, bounds: tuple[float, float, float, float]) -> bool:
    """Tile ids encode the top-left corner of a 10 deg tile, e.g. ``70E_40Nv1_3_2020``."""
    m = _TILE_ID.match(item_id)
    if m is None:
        return True  # unknown naming: let rasterio.merge decide
    lon0 = int(m[1]) * (1 if m[2] == "E" else -1)
    lat0 = int(m[3]) * (1 if m[4] == "N" else -1)
    return not (
        bounds[2] <= lon0 or bounds[0] >= lon0 + 10 or bounds[3] <= lat0 - 10 or bounds[1] >= lat0
    )


@lru_cache(maxsize=1024)
def _snap_cached(lon: float, lat: float, params: SnapParams) -> SnapResult:
    bounds = window_bounds(lon, lat, params)
    occurrence, transform, items = read_occurrence(bounds)
    return snap_from_occurrence(occurrence, transform, lon, lat, params, items)


def snap_from_polygons(
    polygons: list[tuple[Polygon, str]], lon: float, lat: float, params: SnapParams = SnapParams()
) -> SnapResult:
    """Snap ``(lon, lat)`` to one of OpenStreetMap's water areas, clipped and tidied like a JRC
    outline. Raises NoSurfaceWaterError."""
    tap = Point(lon, lat)
    refs = {id(p): ref for p, ref in polygons}
    regions = [p for p, _ in polygons if _approx_area_km2(p, lat) >= MIN_AREA_KM2]
    picked = _nearest_region(regions, tap, params.max_distance_m, _local_metric(lon, lat))
    if picked is None:
        raise NoSurfaceWaterError(
            f"no OpenStreetMap water area within {params.max_distance_m:.0f} m of "
            f"{lat:.5f}, {lon:.5f}"
        )
    region, distance_m = picked
    ref = refs[id(region)]
    anchor = tap if distance_m == 0 else ops.nearest_points(region, tap)[0]
    square = _clip_square(anchor.x, anchor.y, params.max_side_km)
    clipped = not square.covers(region)
    if clipped:
        region = _piece_at(region.intersection(square), anchor)
    shrunk = osm_water.eroded(region, anchor.x, anchor.y)
    poly = _tidy(shrunk, OSM_TIDY_DEG, params.max_vertices)
    area_m2, _ = _GEOD.geometry_area_perimeter(poly)
    if abs(area_m2) / 1e6 < MIN_AREA_KM2:
        raise NoSurfaceWaterError(
            f"only a patch of water smaller than {MIN_AREA_KM2 * 1e6:,.0f} m² near "
            f"{lat:.5f}, {lon:.5f}; too small to assess"
        )
    return SnapResult(
        geometry=_rounded(poly),
        area_km2=round(abs(area_m2) / 1e6, 4),
        permanent_fraction=None,
        distance_m=round(distance_m, 1),
        clipped=clipped,
        eroded=shrunk is not region,
        threshold=None,
        source_items=(f"osm:{ref}",),
        attribution=osm_water.ATTRIBUTION,
        source="osm",
    )


# Bounded like the place-name caches: a result holds an outline, and the snap endpoint is public.
OSM_CACHE = 256
_osm_cache: OrderedDict[tuple[float, float, SnapParams], SnapResult | None] = OrderedDict()


def _snap_osm(lon: float, lat: float, params: SnapParams) -> SnapResult | None:
    """OpenStreetMap's outline at the tap, or None (none, off, or the service failed)."""
    if not osm_water.enabled():
        return None
    key = (lon, lat, params)
    if key not in _osm_cache:
        try:
            polygons = osm_water.water_areas(lon, lat)
            found: SnapResult | None = snap_from_polygons(polygons, lon, lat, params)
        except NoSurfaceWaterError:
            found = None
        except (httpx.HTTPError, ValueError, place_names.BusyError) as exc:  # not cached
            LOGGER.warning("OpenStreetMap water lookup at %s,%s failed (%s)", lat, lon, exc)
            return None
        place_names.remember(_osm_cache, key, found, OSM_CACHE)
    return _osm_cache[key]


def snap(lon: float, lat: float, params: SnapParams = SnapParams()) -> SnapResult:
    """Snap a tap to its water body. ~10 m tap rounding makes repeated taps cache hits.

    JRC first: a tap on its water is that outline. Otherwise OpenStreetMap is asked too (named
    lakes and reservoirs JRC does not have, such as those filled since 2020) and the closer of the
    two wins.
    """
    lon, lat = round(lon, 4), round(lat, 4)
    jrc: SnapResult | None = None
    missing: NoSurfaceWaterError | None = None
    try:
        jrc = _snap_cached(lon, lat, params)
    except NoSurfaceWaterError as exc:
        missing = exc
    if jrc is not None and jrc.distance_m == 0:
        return jrc
    osm = _snap_osm(lon, lat, params)
    if osm is not None and (jrc is None or osm.distance_m < jrc.distance_m):
        return osm
    if jrc is not None:
        return jrc
    raise missing or NoSurfaceWaterError(f"no mapped water near {lat:.5f}, {lon:.5f}")
