"""GeoJSON / shapely helpers."""

from __future__ import annotations

from typing import Any, TypeVar

import numpy as np
import shapely
from pyproj import Geod, Transformer
from shapely.geometry import Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry

G = TypeVar("G", bound=BaseGeometry)

# One assessment reads every pixel inside the outline: 2,500 km² (about 50 km by 50 km) holds any lake
# or reservoir basin a person samples, and keeps one request from reading a continent.
MAX_AREA_KM2 = 2500.0
MIN_AREA_KM2 = 0.001  # 1,000 m²: ten Sentinel-2 pixels


def reproject(transformer: Transformer, geom: G) -> G:
    """``geom`` with every coordinate passed through ``transformer`` (pyproj, always_xy).

    Replaces the deprecated ``shapely.ops.transform(transformer.transform, geom)``: same pyproj
    call, vectorised over the coordinate array.
    """

    def project(xy: np.ndarray) -> np.ndarray:
        x, y = transformer.transform(xy[:, 0], xy[:, 1])
        return np.column_stack([x, y])

    out: G = shapely.transform(geom, project)
    return out


def polygon_from_geojson(geometry: dict[str, Any]) -> Polygon:
    """Return a Shapely polygon for a GeoJSON ``Polygon`` geometry."""
    geom = shape(geometry)
    if geom.geom_type != "Polygon":
        raise ValueError(f"expected GeoJSON Polygon, got {geom.geom_type}")
    return geom


def centroid_geojson(geometry: dict[str, Any]) -> dict[str, Any]:
    """Return the centroid as a GeoJSON ``Point``."""
    poly = polygon_from_geojson(geometry)
    return mapping(poly.centroid)


_GEOD = Geod(ellps="WGS84")


def area_km2(geometry: dict[str, Any]) -> float:
    """Approximate the polygon area in km² using the WGS84 ellipsoid."""
    poly = polygon_from_geojson(geometry)
    area_m2, _ = _GEOD.geometry_area_perimeter(poly)
    return abs(area_m2) / 1_000_000.0


def bounds(geometry: dict[str, Any]) -> tuple[float, float, float, float]:
    """Return ``(minx, miny, maxx, maxy)`` of the geometry."""
    poly = polygon_from_geojson(geometry)
    minx, miny, maxx, maxy = poly.bounds
    return float(minx), float(miny), float(maxx), float(maxy)
