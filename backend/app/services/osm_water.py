"""Water outlines from OpenStreetMap: the second source for a tapped lake.

JRC Global Surface Water (:mod:`app.services.surface_water`) is the first source: measured from
36 years of Landsat, but its record ends in 2020 and keeps only water seen in at least half of the
observations, so reservoirs filled since then and some lakes it saw too rarely are missing.
OpenStreetMap maps those by hand. Nominatim's reverse lookup at the tap (``layer=natural``, the
same service that names outlines, :mod:`app.services.place_names`) returns the nearest named
water feature with its outline; an area (not a river line) under the tap or within the search
distance is used, clipped and tidied like a JRC outline and set back one Sentinel-2 pixel from the
shore.

Nominatim indexes named features only, so an unnamed pond JRC does not have still falls back to
the square. The Overpass API returns unnamed water too, but every public instance timed out or
answered 502 when this was built (21 Oct 2026), too unreliable to keep someone waiting on a tap.
"""

from __future__ import annotations

from typing import Any

from pyproj import Transformer
from shapely.geometry import MultiPolygon, Point, Polygon, shape
from shapely.validation import make_valid

from app.services import place_names
from app.utils.geo import MIN_AREA_KM2, reproject

ATTRIBUTION = "Water outline © OpenStreetMap contributors (ODbL 1.0), via Nominatim"
ERODE_M = 10.0  # one Sentinel-2 pixel back from the shore
_AREA_TYPES = frozenset(
    {
        "water",
        "lake",
        "reservoir",
        "pond",
        "basin",
        "lagoon",
        "bay",
        "riverbank",
        "fishpond",
        "oxbow",
    }
)


def enabled() -> bool:
    return place_names.enabled()


def water_areas(lon: float, lat: float) -> list[tuple[Polygon, str]]:
    """OpenStreetMap's water area at the point (the nearest named one), as polygons with their
    element (``way/123``, ``relation/456``); empty when the nearest water is a line or land."""
    # The same lookup (and cache entry) that names the outline: one Nominatim request for both.
    hit = place_names.reverse_natural(lon, lat, polygon_threshold=place_names.OUTLINE_THRESHOLD_DEG)
    if not hit or not _is_water_area(hit):
        return []
    try:
        area: Any = make_valid(shape(hit["geojson"]))
    except (KeyError, TypeError, ValueError, AttributeError):
        return []
    parts = area.geoms if hasattr(area, "geoms") else [area]
    ref = f"{hit.get('osm_type')}/{hit.get('osm_id')}"
    return [(p, ref) for p in parts if isinstance(p, Polygon) and not p.is_empty]


def _is_water_area(hit: dict[str, Any]) -> bool:
    geometry = hit.get("geojson") or {}
    if geometry.get("type") not in ("Polygon", "MultiPolygon"):
        return False  # a river or canal line: not an outline
    return hit.get("category") == "water" or hit.get("type") in _AREA_TYPES


def eroded(poly: Polygon, lon: float, lat: float) -> Polygon:
    """Set back ``ERODE_M`` from the shore; the original when that leaves (almost) nothing."""
    local = f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m"
    to_metric = Transformer.from_crs("EPSG:4326", local, always_xy=True)
    to_lonlat = Transformer.from_crs(local, "EPSG:4326", always_xy=True)
    inner = reproject(to_metric, poly).buffer(-ERODE_M)
    if inner.is_empty or inner.area / 1e6 < MIN_AREA_KM2:
        return poly
    shrunk = reproject(to_lonlat, inner)
    if isinstance(shrunk, MultiPolygon):  # a narrow neck split the water: keep the tap's piece
        tap = Point(lon, lat)
        shrunk = min(shrunk.geoms, key=lambda g: g.distance(tap))
    return shrunk if isinstance(shrunk, Polygon) else poly


__all__ = ["ATTRIBUTION", "enabled", "eroded", "water_areas"]
