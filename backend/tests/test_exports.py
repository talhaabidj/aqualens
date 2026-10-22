"""Open-data exports: STAC Collection, ItemCollection paging, Item, and CSV."""

from __future__ import annotations

import csv
import io

import pystac
from sqlmodel import Session

from app.core.database import get_engine
from app.services.exports import CSV_FIELDS, PC_ITEM_URL
from app.services.pipeline import run_full
from tests.test_pipeline import _seed_session, _seed_water_body


def _assessments(sample_polygon, n=1):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        ids = [_seed_session(db, wb).id for _ in range(n)]
        wb_id = wb.id
    for session_id in ids:
        run_full(session_id)
    return wb_id, ids


def test_item_is_valid_stac_and_traces_back_to_its_scene(client, sample_polygon):
    _, [session_id] = _assessments(sample_polygon)
    body = client.get(f"/api/v1/stac/items/{session_id}").json()
    # Parses as STAC 1.1 (root dropped so pystac does not try to fetch it over the network).
    item = pystac.Item.from_dict(
        {**body, "links": [x for x in body["links"] if x["rel"] != "root"]}
    )
    assert item.id == str(session_id) and item.collection_id == "aqualens-assessments"
    p = item.properties
    assert p["aqualens:level"] in {"low", "medium", "high"} and 0 <= p["aqualens:score"] <= 100
    assert set(p["aqualens:indices"]) == {"NDWI", "MNDWI", "NDTI", "NDCI", "NDVI", "WRI"}
    assert p["aqualens:footprint"]["co2e_g"] > 0
    rels = {link.rel: link.href for link in item.links}
    assert rels["derived_from"].startswith(PC_ITEM_URL) and rels["alternate"].endswith(
        f"/sessions/{session_id}"
    )
    assert item.assets["report"].href.endswith(f"/sessions/{session_id}/report")


def test_collection_and_paged_items(client, sample_polygon):
    _assessments(sample_polygon, n=3)
    body = client.get("/api/v1/stac").json()
    collection = pystac.Collection.from_dict(
        {**body, "links": [x for x in body["links"] if x["rel"] not in {"root", "self"}]}
    )
    assert collection.id == "aqualens-assessments" and "3 completed" in collection.description
    page = client.get("/api/v1/stac/items?limit=2").json()
    assert page["numberMatched"] == 3 and page["numberReturned"] == 2
    nxt = next(link["href"] for link in page["links"] if link["rel"] == "next")
    rest = client.get(nxt.split("/api/v1", 1)[1].join(["/api/v1", ""])).json()
    assert rest["numberReturned"] == 1 and not any(link["rel"] == "next" for link in rest["links"])


def test_unknown_or_unfinished_assessment_is_404(client, sample_polygon):
    with Session(get_engine()) as db:
        pending = _seed_session(db, _seed_water_body(db, sample_polygon)).id
    assert client.get(f"/api/v1/stac/items/{pending}").status_code == 404


def test_csv_has_one_row_per_assessment(client, sample_polygon):
    wb_id, ids = _assessments(sample_polygon, n=2)
    response = client.get(f"/api/v1/exports/assessments.csv?water_body_id={wb_id}")
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert list(rows[0]) == CSV_FIELDS and sorted(r["assessment_id"] for r in rows) == sorted(
        map(str, ids)
    )
    assert all(r["level"] in {"low", "medium", "high"} and r["NDCI"] for r in rows)


def test_geojson_has_flat_properties_and_a_latest_layer(client, sample_polygon):
    wb_id, _ids = _assessments(sample_polygon, n=2)
    response = client.get(f"/api/v1/exports/assessments.geojson?water_body_id={wb_id}")
    assert response.headers["content-type"].startswith("application/geo+json")
    body = response.json()
    assert body["type"] == "FeatureCollection" and len(body["features"]) == 2
    feature = body["features"][0]
    assert feature["geometry"]["type"] in {"Polygon", "MultiPolygon"}
    assert set(CSV_FIELDS) <= set(feature["properties"])  # flat, GIS-ready columns
    assert feature["properties"]["water_body_id"] == str(wb_id)
    latest = client.get(f"/api/v1/exports/assessments.geojson?water_body_id={wb_id}&latest=true")
    assert [f["id"] for f in latest.json()["features"]] == [body["features"][0]["id"]]


def test_exports_carry_confidence_and_publish_no_score_for_an_insufficient_look(
    client, sample_polygon
):
    from app.models.session import MonitoringSession

    wb_id, [scored, unscored] = _assessments(sample_polygon, n=2)
    with Session(get_engine()) as db:
        sess = db.get(MonitoringSession, unscored)
        sess.quality = {"level": "insufficient", "reasons": ["only 9 clear water pixels"]}
        db.add(sess)
        db.commit()
    item = client.get(f"/api/v1/stac/items/{unscored}").json()["properties"]
    assert item["aqualens:score"] is None and item["aqualens:level"] is None
    assert item["aqualens:score_lab_rms"] is None
    assert (
        item["aqualens:confidence"] == "insufficient" and "not enough clear water" in item["title"]
    )
    ok = client.get(f"/api/v1/stac/items/{scored}").json()["properties"]
    assert (
        ok["aqualens:confidence"] in {"high", "medium", "low"} and ok["aqualens:score"] is not None
    )
    # How far lab samples land from a score, next to the much narrower pixel range of this look.
    assert ok["aqualens:score_lab_rms"] == 24.2
    assert "aqualens:score_ci" not in ok and "aqualens:score_pixel_range_90" in ok

    gems = client.get(f"/api/v1/exports/gems.csv?water_body_id={wb_id}")
    assert "not SDG 6.3.2 core parameters" in gems.headers["x-aqualens-note"]
    rows = list(csv.DictReader(io.StringIO(gems.text)))
    assert {r["assessment_id"] for r in rows} == {str(scored)}  # the unscored look is left out
    params = {r["parameter"] for r in rows}
    assert {
        "Water-quality risk score",
        "Water-quality risk level",
        "Turbidity index (NDTI)",
    } <= params
    assert all(
        r["data_quality"].startswith("confidence ") and r["method"].startswith("Sentinel-2")
        for r in rows
    )


def test_a_name_that_looks_like_a_formula_opens_as_text(client, sample_polygon):
    """Anyone can name a water body; a spreadsheet must not run it (CSV injection)."""
    from app.models.water_body import WaterBody

    wb_id, _ = _assessments(sample_polygon)
    formula = '=HYPERLINK("https://example.org","open")'
    with Session(get_engine()) as db:
        wb = db.get(WaterBody, wb_id)
        assert wb is not None
        wb.name = formula
        db.add(wb)
        db.commit()
    for path in ("assessments.csv", "gems.csv"):
        text = client.get(f"/api/v1/exports/{path}?water_body_id={wb_id}").text
        rows = list(csv.DictReader(io.StringIO(text)))
        names = [v for row in rows for v in row.values() if "HYPERLINK" in (v or "")]
        assert names and all(v == "'" + formula for v in names), path
    rows = list(
        csv.DictReader(
            io.StringIO(client.get(f"/api/v1/exports/assessments.csv?water_body_id={wb_id}").text)
        )
    )
    assert float(rows[0]["NDTI"]) < 0  # a negative number is still a number
