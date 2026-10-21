"""Names for outlines picked on the map, from OpenStreetMap.

A lake traced from a tap, or a square around a pin, arrives without a name, and its coordinates
say nothing about which water it is. Nominatim's reverse lookup
(https://nominatim.org/release-docs/latest/api/Reverse/) names the water feature at the point
(``layer=natural``: "Kalar Kahar Lake"), else the place around it ("Near G-9/2, Islamabad").

Used within the OSM Foundation's usage policy
(https://operations.osmfoundation.org/policies/nominatim/): an identifying User-Agent, at most
one request a second from this process, and every answer cached (failures are not). A caller
waits a bounded time for its turn, so a burst of map taps cannot hold the API's request threads.
Off with the sample provider (the offline demo, the tests and CI), and best effort: on any
failure the coordinates stay.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any

import httpx
from pyproj import Transformer
from shapely.geometry import Point, shape

from app.core.config import get_settings
from app.core.logging import get_logger
from app.utils.geo import reproject

LOGGER = get_logger(__name__)

URL = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT = "AquaLens/1.1 (+https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens)"
MIN_INTERVAL_S = 1.1  # the policy's ceiling is one request a second
TIMEOUT_S = 5.0
MAX_LEN = 160  # WaterBody.name
# A water feature further than this from the point names other water (a river past the pond).
MAX_OFFSET_M = 200.0
# The natural lookup asks for the feature's outline, simplified on the server to about 5 m: the
# distance check needs it, and the OpenStreetMap lake outline (app.services.osm_water) reuses it.
OUTLINE_THRESHOLD_DEG = 0.00005
WAIT_S = 2.0  # longest a map tap waits for its turn; a background run may wait longer

_WATER_TYPES = frozenset(
    {
        "water", "lake", "reservoir", "pond", "basin", "bay", "lagoon", "wetland", "river",
        "riverbank", "canal", "stream", "dam", "oxbow", "fishpond", "reflecting_pool", "strait",
    }
)  # fmt: skip
_PLACE_KEYS = (
    "suburb", "neighbourhood", "quarter", "hamlet", "village", "town", "city_district", "city",
    "municipality", "county", "state_district", "state",
)  # fmt: skip
_TOWN_KEYS = ("city", "town", "municipality", "county", "state_district", "state")

_lock = threading.Lock()
_last_request = 0.0
# Bounded, oldest out first: the snap endpoint is public, and a hit holds a whole lake outline.
CACHE_NAMES = 4096
CACHE_HITS = 256
_cache: OrderedDict[tuple[float, float], str] = OrderedDict()  # "" = nothing known there
_hits: OrderedDict[tuple[float, float, float | None], dict[str, Any] | None] = OrderedDict()


def remember(cache: OrderedDict[Any, Any], key: Any, value: Any, limit: int) -> None:
    """Store ``value`` and evict the oldest entries past ``limit``."""
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > limit:
        cache.popitem(last=False)


class BusyError(RuntimeError):
    """No turn within the wait: the lookup is skipped, like a failure (not cached)."""


def enabled() -> bool:
    settings = get_settings()
    return settings.aqualens_place_names and not settings.aqualens_use_sample_provider


def name_at(lon: float, lat: float, *, wait_s: float = WAIT_S) -> str | None:
    """The name of the water at a point, else "Near <place>"; None when nothing is known."""
    if not enabled():
        return None
    key = (round(lat, 4), round(lon, 4))  # about 11 m
    if key not in _cache:
        try:
            hit = reverse_natural(lon, lat, polygon_threshold=OUTLINE_THRESHOLD_DEG, wait_s=wait_s)
            name = _water_name(hit, *key) or _near(_reverse(*key, wait_s=wait_s))
        except (httpx.HTTPError, ValueError, BusyError) as exc:
            LOGGER.warning(
                "Place name lookup at %s,%s failed (%s); keeping coordinates", lat, lon, exc
            )
            return None  # not cached: a passing failure is tried again next time
        remember(_cache, key, (name or "")[:MAX_LEN].strip(), CACHE_NAMES)
    return _cache[key] or None


def reverse_natural(
    lon: float, lat: float, *, polygon_threshold: float | None = None, wait_s: float = WAIT_S
) -> dict[str, Any] | None:
    """Nominatim's nearest natural feature (water, waterway, ...) at a point, with its outline as
    ``geojson`` when ``polygon_threshold`` (degrees, simplified on the server) is given. Raises
    ``httpx.HTTPError`` or :class:`BusyError` when the service fails; callers decide what that means.
    """
    if not enabled():
        return None
    key = (round(lat, 4), round(lon, 4), polygon_threshold)
    if key not in _hits:
        hit = _reverse(
            key[0], key[1], layer="natural", polygon_threshold=polygon_threshold, wait_s=wait_s
        )
        remember(_hits, key, hit, CACHE_HITS)
    return _hits[key]


def _reverse(
    lat: float,
    lon: float,
    *,
    layer: str | None = None,
    polygon_threshold: float | None = None,
    wait_s: float = WAIT_S,
) -> dict[str, Any] | None:
    global _last_request
    params = {
        "lat": f"{lat:.5f}",
        "lon": f"{lon:.5f}",
        "format": "jsonv2",
        "zoom": "14",
        "addressdetails": "1",
    }
    if layer:
        params["layer"] = layer
    if polygon_threshold is not None:
        params["polygon_geojson"] = "1"
        params["polygon_threshold"] = f"{polygon_threshold:g}"
    deadline = time.monotonic() + wait_s
    if not _lock.acquire(timeout=wait_s):  # one request at a time, a second apart
        raise BusyError(f"no Nominatim turn within {wait_s:g} s")
    try:
        wait = _last_request + MIN_INTERVAL_S - time.monotonic()
        if wait > 0:
            if time.monotonic() + wait > deadline:
                raise BusyError(f"no Nominatim turn within {wait_s:g} s")
            time.sleep(wait)
        try:
            response = httpx.get(
                URL,
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "en"},
                timeout=TIMEOUT_S,
            )
        finally:
            _last_request = time.monotonic()
    finally:
        _lock.release()
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, dict) and "error" not in data else None


def _water_name(hit: dict[str, Any] | None, lat: float, lon: float) -> str | None:
    if not hit or not (hit.get("name") or "").strip():
        return None
    category, kind = hit.get("category"), hit.get("type")
    if not (category in ("water", "waterway") or kind in _WATER_TYPES):
        return None
    distance = _distance_m(hit.get("geojson"), lat, lon)
    if distance is None or distance > MAX_OFFSET_M:
        return None
    return str(hit["name"]).strip()


def _distance_m(geojson: Any, lat: float, lon: float) -> float | None:
    """Metres from the point to the feature's geometry (0 inside an area); None without one."""
    try:
        feature = shape(geojson)
    except (TypeError, ValueError, AttributeError, KeyError):
        return None
    if feature.is_empty:
        return None
    local = f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m"
    to_metric = Transformer.from_crs("EPSG:4326", local, always_xy=True)
    return float(reproject(to_metric, feature).distance(Point(0.0, 0.0)))


def _near(hit: dict[str, Any] | None) -> str | None:
    if not hit:
        return None
    address = hit.get("address") or {}
    place = (hit.get("name") or "").strip() or next(
        (str(address[k]).strip() for k in _PLACE_KEYS if address.get(k)), ""
    )
    if not place:
        return None
    town = next(
        (str(address[k]).strip() for k in _TOWN_KEYS if address.get(k) and address[k] != place),
        "",
    )
    return f"Near {place}, {town}" if town else f"Near {place}"


__all__ = ["OUTLINE_THRESHOLD_DEG", "BusyError", "enabled", "name_at", "reverse_natural"]
