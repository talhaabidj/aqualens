"""Open-data exports of completed assessments: STAC (the catalogue standard EO researchers use) and CSV.

Each completed assessment is a STAC Item: the area's polygon, the satellite scene's date, the
AquaLens score, level, indices and science version, the footprint receipt, and a ``derived_from``
link to the Sentinel-2 item on Microsoft Planetary Computer, so anyone can trace a number back to
its pixels. All AquaLens-specific fields use the ``aqualens:`` prefix.

Pure functions over database rows; the endpoints in ``app.api.v1.endpoints.exports`` add paging.
Time complexity O(n) in the number of assessments exported.
"""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime, time
from typing import Any

from app.models.footprint import AssessmentFootprint
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession
from app.models.spectral_index import IndexName, SpectralIndex
from app.models.water_body import WaterBody
from app.services.planner import SIGMA_DEFAULT

STAC_VERSION = "1.1.0"
COLLECTION_ID = "aqualens-assessments"
PC_ITEM_URL = (
    "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/"
)
INDEX_ORDER = [name.value for name in IndexName]


def bbox(geometry: dict[str, Any]) -> list[float]:
    coords: list[tuple[float, float]] = []

    def walk(node: Any) -> None:
        if isinstance(node, list | tuple) and node and isinstance(node[0], int | float):
            coords.append((float(node[0]), float(node[1])))
        elif isinstance(node, list | tuple):
            for child in node:
                walk(child)

    walk(geometry.get("coordinates", []))
    xs, ys = [c[0] for c in coords], [c[1] for c in coords]
    return [min(xs), min(ys), max(xs), max(ys)]


def iso(value: datetime) -> str:
    aware = value if value.tzinfo else value.replace(tzinfo=UTC)
    return aware.astimezone(UTC).isoformat().replace("+00:00", "Z")


def stac_item(
    sess: MonitoringSession,
    wb: WaterBody,
    risk: RiskAssessment,
    indices: list[SpectralIndex],
    footprint: AssessmentFootprint | None,
    *,
    api_base: str,
    site_base: str,
) -> dict[str, Any]:
    """One completed assessment as a STAC 1.1 Item (a GeoJSON Feature).

    An assessment that saw too little clear water ("insufficient" confidence) has no score or
    level here either, as everywhere in AquaLens.
    """
    quality = sess.quality or {}
    scored = quality.get("level") != "insufficient"
    window = {
        "start_datetime": iso(datetime.combine(sess.start_date, time.min)),
        "end_datetime": iso(datetime.combine(sess.end_date, time.max.replace(microsecond=0))),
    }
    properties: dict[str, Any] = {
        "datetime": iso(sess.scene_capture_date) if sess.scene_capture_date else None,
        **window,
        "title": (
            f"{wb.name}: {risk.level.value} ({risk.score * 100:.0f}/100)"
            if scored
            else f"{wb.name}: not enough clear water to score"
        ),
        "eo:cloud_cover": sess.scene_cloud_cover,
        "aqualens:water_body": wb.name,
        "aqualens:water_body_id": str(wb.id),
        "aqualens:score": round(risk.score * 100.0, 2) if scored else None,
        "aqualens:level": risk.level.value if scored else None,
        "aqualens:urgency": risk.urgency.value if scored else None,
        "aqualens:confidence": quality.get("level"),
        "aqualens:confidence_reasons": quality.get("reasons", []),
        # How far lab samples land from a score (RMS, points; the sampling planner's figure), and
        # the 90 % pixel-bootstrap range of this look, which is far narrower: it only says how
        # the score varies across the image's pixels.
        "aqualens:score_lab_rms": SIGMA_DEFAULT if scored else None,
        "aqualens:score_pixel_range_90": (
            [round(v * 100.0, 1) for v in quality["hazard_ci"]]
            if scored and quality.get("hazard_ci")
            else None
        ),
        "aqualens:chla_estimate_ug_l": quality.get("chla_ug_l") if scored else None,
        "aqualens:drinking_water_source": wb.drinking_water_source,
        "aqualens:science_version": risk.science_version,
        "aqualens:water_fraction": sess.water_fraction,
        "aqualens:aoi_type": sess.aoi_type.value if sess.aoi_type else None,
        "aqualens:indices": {
            i.name.value: i.value
            for i in sorted(indices, key=lambda i: INDEX_ORDER.index(i.name.value))
        },
        "aqualens:scene_id": sess.scene_id,
        "created": iso(sess.created_at),
        "updated": iso(sess.updated_at),
    }
    if footprint is not None:
        properties["aqualens:footprint"] = {
            "co2e_g": footprint.co2e_g,
            "energy_wh": footprint.energy_wh,
            "water_ml": footprint.water_ml,
            "method_version": footprint.method_version,
        }
    links = [
        {"rel": "self", "href": f"{api_base}/stac/items/{sess.id}", "type": "application/geo+json"},
        {"rel": "collection", "href": f"{api_base}/stac", "type": "application/json"},
        {"rel": "root", "href": f"{api_base}/stac", "type": "application/json"},
        {
            "rel": "alternate",
            "href": f"{site_base}/sessions/{sess.id}",
            "type": "text/html",
            "title": "Assessment page",
        },
    ]
    if sess.scene_id:
        links.append({"rel": "derived_from", "href": PC_ITEM_URL + sess.scene_id, "type": "application/geo+json",
                      "title": "Sentinel-2 L2A source scene"})  # fmt: skip
    return {
        "type": "Feature",
        "stac_version": STAC_VERSION,
        "stac_extensions": [],
        "id": str(sess.id),
        "collection": COLLECTION_ID,
        "geometry": wb.geometry,
        "bbox": bbox(wb.geometry),
        "properties": properties,
        "links": links,
        "assets": {
            "report": {
                "href": f"{api_base}/sessions/{sess.id}/report",
                "type": "application/pdf",
                "title": "Assessment report (PDF)",
                "roles": ["metadata"],
            }
        },
    }


def collection(
    api_base: str, *, spatial: list[float], temporal: list[str | None], count: int
) -> dict[str, Any]:
    return {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "stac_extensions": [],
        "id": COLLECTION_ID,
        "title": "AquaLens water-quality screening assessments",
        "description": (
            f"{count} completed AquaLens assessments: satellite-based water-quality screening scores "
            "(advisory, not lab results) derived from Copernicus Sentinel-2 L2A. Each item links to "
            "its source scene."
        ),
        # Data licence of the derived assessments has not been chosen; NOTICE.md lists the terms of
        # every source. Code is MIT.
        "license": "other",
        "extent": {"spatial": {"bbox": [spatial]}, "temporal": {"interval": [temporal]}},
        "links": [
            {"rel": "self", "href": f"{api_base}/stac", "type": "application/json"},
            {"rel": "root", "href": f"{api_base}/stac", "type": "application/json"},
            {"rel": "items", "href": f"{api_base}/stac/items", "type": "application/geo+json"},
            {
                "rel": "license",
                "href": "https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/NOTICE.md",
                "type": "text/markdown",
                "title": "Data sources and their terms",
            },
        ],
    }


CSV_FIELDS = [
    "assessment_id", "water_body", "longitude", "latitude", "scene_id", "scene_date", "cloud_cover",
    "score", "level", "urgency", "confidence", "chla_estimate_ug_l", "science_version",
    "water_fraction", *INDEX_ORDER, "co2e_g",
]  # fmt: skip


def flat_row(item: dict[str, Any]) -> dict[str, Any]:
    """One assessment as flat fields (the CSV columns), from its STAC item."""
    p, (w, s, e, n) = item["properties"], item["bbox"]
    return {
        "assessment_id": item["id"],
        "water_body": p["aqualens:water_body"],
        "longitude": round((w + e) / 2, 6),
        "latitude": round((s + n) / 2, 6),
        "scene_id": p["aqualens:scene_id"],
        "scene_date": (p["datetime"] or "")[:10],
        "cloud_cover": p["eo:cloud_cover"],
        "score": p["aqualens:score"],
        "level": p["aqualens:level"],
        "urgency": p["aqualens:urgency"],
        "confidence": p["aqualens:confidence"],
        "chla_estimate_ug_l": p["aqualens:chla_estimate_ug_l"],
        "science_version": p["aqualens:science_version"],
        "water_fraction": p["aqualens:water_fraction"],
        **{k: p["aqualens:indices"].get(k) for k in INDEX_ORDER},
        "co2e_g": (p.get("aqualens:footprint") or {}).get("co2e_g"),
    }


# A spreadsheet reads a cell that starts with one of these as a formula. Anyone can name a water
# body, so text cells are written with a leading apostrophe instead (OWASP "CSV injection").
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: Any) -> Any:
    """``value`` as a CSV cell that opens as text: numbers stay numbers."""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def _csv(fields: list[str], rows: Any) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _safe_cell(v) for k, v in row.items()})
    return out.getvalue()


def csv_text(items: list[dict[str, Any]]) -> str:
    """Flat CSV of STAC items (one row per assessment), for spreadsheets and SDG reporting."""
    return _csv(CSV_FIELDS, (flat_row(item) for item in items))


def geojson(items: list[dict[str, Any]], *, latest: bool = False) -> dict[str, Any]:
    """A GeoJSON FeatureCollection for GIS tools (QGIS, ArcGIS, geopandas): each water body's
    outline with the CSV columns as flat properties. ``latest`` keeps the newest assessment of
    each water body (items arrive newest first), which is a ready-made map layer."""
    seen: set[str] = set()
    features = []
    for item in items:
        water_body_id = item["properties"]["aqualens:water_body_id"]
        if latest:
            if water_body_id in seen:
                continue
            seen.add(water_body_id)
        properties = {"water_body_id": water_body_id, **flat_row(item)}
        features.append({"type": "Feature", "id": item["id"], "geometry": item["geometry"],
                         "properties": properties})  # fmt: skip
    return {"type": "FeatureCollection", "features": features}


# GEMS/Water-style long format: one row per station, date and parameter.
GEMS_FIELDS = [
    "station_id", "station_name", "latitude", "longitude", "drinking_water_source", "sample_date",
    "parameter", "value", "unit", "method", "data_quality", "science_version", "assessment_id",
]  # fmt: skip
EO_METHOD = "Sentinel-2 L2A (ESA), AquaLens science {v}"
GEMS_NOTE = (
    "Supplementary Earth-observation indicators (satellite, not in-situ samples). They are not SDG "
    "6.3.2 core parameters (oxygen, salinity, nitrogen, phosphorus, acidity); countries may use "
    "them in Level 2 reporting alongside in-situ monitoring."
)


def gems_rows(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scored assessments as GEMS/Water-style rows; looks with too little clear water are left out."""
    rows: list[dict[str, Any]] = []
    for item in items:
        p, (w, s, e, n) = item["properties"], item["bbox"]
        if p["aqualens:level"] is None:
            continue
        version = p["aqualens:science_version"]
        base = {
            "station_id": p["aqualens:water_body_id"],
            "station_name": p["aqualens:water_body"],
            "latitude": round((s + n) / 2, 6),
            "longitude": round((w + e) / 2, 6),
            "drinking_water_source": p["aqualens:drinking_water_source"],
            "sample_date": (p["datetime"] or "")[:10],
            "data_quality": f"confidence {p['aqualens:confidence'] or 'not recorded'}",
            "science_version": version,
            "assessment_id": item["id"],
        }
        method = EO_METHOD.format(v=version)
        if p["aqualens:chla_estimate_ug_l"] is not None:
            rows.append({**base, "parameter": "Chlorophyll-a (estimated)",
                         "value": p["aqualens:chla_estimate_ug_l"], "unit": "ug/L",
                         "method": f"{method}; NDCI, Mishra & Mishra (2012); experimental"})  # fmt: skip
        ndti = p["aqualens:indices"].get("NDTI")
        if ndti is not None:
            rows.append({**base, "parameter": "Turbidity index (NDTI)", "value": round(ndti, 4),
                         "unit": "dimensionless", "method": f"{method}; (red - green)/(red + green)"})  # fmt: skip
        rows.append({**base, "parameter": "Water-quality risk score", "value": p["aqualens:score"],
                     "unit": "0-100", "method": f"{method}; advisory screening"})  # fmt: skip
        rows.append({**base, "parameter": "Water-quality risk level", "value": p["aqualens:level"],
                     "unit": "low/medium/high", "method": f"{method}; WHO chlorophyll alert levels"})  # fmt: skip
    return rows


def gems_csv_text(items: list[dict[str, Any]]) -> str:
    """GEMS/Water-style CSV of :func:`gems_rows`."""
    return _csv(GEMS_FIELDS, gems_rows(items))
