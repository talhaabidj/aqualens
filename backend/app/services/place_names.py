"""Names for outlines picked on the map, from OpenStreetMap.

A lake traced from a tap, or a square around a pin, arrives without a name, and its coordinates
say nothing about which water it is. Nominatim's reverse lookup
(https://nominatim.org/release-docs/latest/api/Reverse/) names the water feature at the point
(``layer=natural``: "Kalar Kahar Lake"), else the place around it ("Near G-9/2, Islamabad").

Used within the OSM Foundation's usage policy
(https://operations.osmfoundation.org/policies/nominatim/): an identifying User-Agent, at most
one request a second from this process, and every answer cached. Off with the sample provider
(the offline demo, the tests and CI), and best effort: on any failure the coordinates stay.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

LOGGER = get_logger(__name__)

URL = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT = "AquaLens/1.1 (+https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens)"
MIN_INTERVAL_S = 1.1  # the policy's ceiling is one request a second
TIMEOUT_S = 5.0
MAX_LEN = 160  # WaterBody.name
# A water feature further than this from the point names other water (a river past the pond).
MAX_OFFSET_DEG = 0.002  # about 200 m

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
_cache: dict[tuple[float, float], str] = {}


def enabled() -> bool:
    settings = get_settings()
    return settings.aqualens_place_names and not settings.aqualens_use_sample_provider


def name_at(lon: float, lat: float) -> str | None:
    """The name of the water at a point, else "Near <place>"; None when nothing is known."""
    if not enabled():
        return None
    key = (round(lat, 4), round(lon, 4))  # about 11 m
    if key in _cache:
        return _cache[key]
    try:
        water = _water_name(_reverse(*key, layer="natural"), *key)
        name = water or _near(_reverse(*key))
    except (httpx.HTTPError, ValueError) as exc:
        LOGGER.warning("Place name lookup at %s,%s failed (%s); keeping coordinates", lat, lon, exc)
        return None  # not cached: a passing failure is tried again next time
    if name:
        _cache[key] = name[:MAX_LEN].strip()
    return _cache.get(key)


def _reverse(lat: float, lon: float, *, layer: str | None = None) -> dict[str, Any] | None:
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
    with _lock:  # one request at a time, a second apart
        wait = _last_request + MIN_INTERVAL_S - time.monotonic()
        if wait > 0:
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
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, dict) and "error" not in data else None


def _water_name(hit: dict[str, Any] | None, lat: float, lon: float) -> str | None:
    if not hit or not (hit.get("name") or "").strip():
        return None
    category, kind = hit.get("category"), hit.get("type")
    if not (category in ("water", "waterway") or kind in _WATER_TYPES):
        return None
    try:  # [south, north, west, east]
        south, north, west, east = (float(v) for v in hit["boundingbox"])
    except (KeyError, TypeError, ValueError):
        return None
    pad = MAX_OFFSET_DEG
    if not (south - pad <= lat <= north + pad and west - pad <= lon <= east + pad):
        return None
    return str(hit["name"]).strip()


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


__all__ = ["enabled", "name_at"]
