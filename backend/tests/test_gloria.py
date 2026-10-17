"""GLORIA lab truth: which samples count, the region breakdown, and the bundled match-ups."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from app.science import gloria, noaa


def row(**over: str) -> dict[str, str]:
    base = {
        "GLORIA_ID": "GID_1",
        "Site_name": "Lake Garda",
        "Country_code": "IT",
        "Latitude": "45.6",
        "Longitude": "10.6",
        "Date_Time_UTC": "2018-07-04T10:15",
        "Water_body_type": "1",
        "Chla": "3.2",
        "Chla_plus_phaeo": "4.0",
        "Dataset_ID": "GiardinoC_IT",
    }
    return {**base, **over}


def test_only_inland_sentinel2_era_samples_with_lab_chlorophyll_count():
    rows = [
        row(),
        row(GLORIA_ID="river", Water_body_type="4"),
        row(GLORIA_ID="estuary", Water_body_type="2"),
        row(GLORIA_ID="coast", Water_body_type="3"),
        row(GLORIA_ID="other", Water_body_type="5"),
        row(GLORIA_ID="uncorrected-only", Chla="NaN"),
        row(GLORIA_ID="before-s2", Date_Time_UTC="2015-08-01T10:00"),
        row(GLORIA_ID="erie", Latitude="41.7", Longitude="-83.2"),
        row(GLORIA_ID="no-position", Latitude="NaN"),
    ]
    kept = gloria.select(rows)
    assert [s.gloria_id for s in kept] == ["GID_1", "river"]
    assert kept[1].water_body == "river" and kept[0].chla == 3.2


def test_a_date_without_a_time_is_read_as_local_solar_noon():
    assert gloria.sample_time("2018-07-04T10:15", 10.6) == datetime(2018, 7, 4, 10, 15)
    assert gloria.sample_time("2011-05-05T", -90.0) == datetime(2011, 5, 5, 18, 0)


def test_countries_map_to_regions():
    assert gloria.region("ch") == "Europe" and gloria.region("NZ") == "Oceania"
    assert gloria.region("XX") == "Other"


def _matchup(name: str, ndci: float, chla: float, level: str) -> noaa.MatchUp:
    return noaa.MatchUp(
        name, "item", "05.00", "04.00 onwards (offset)", chla, None, ndci, 50.0, level
    )


def test_summary_adds_regions_and_where_the_samples_come_from():
    samples = gloria.select(
        [
            row(GLORIA_ID=f"GID_{i}", Country_code=c, Site_name=site, Chla=str(chla))
            for i, (c, site, chla) in enumerate(
                [("IT", "Garda", 2.0), ("IT", "Garda", 30.0), ("NZ", "Rotorua", 15.0)]
            )
        ]
    )
    matchups = [
        _matchup("2018-07-04_GID_0", -0.1, 2.0, "low"),
        _matchup("2018-07-04_GID_1", 0.2, 30.0, "high"),
        _matchup("2018-07-04_GID_2", 0.05, 15.0, "medium"),
    ]
    summary = gloria.summarise(matchups, samples)
    assert set(summary["by_region"]) == {"Europe", "Oceania"}
    assert summary["by_region"]["Europe"]["n"] == 2
    assert summary["countries"] == ["IT", "NZ"] and summary["places"] == 2
    assert summary["samples_considered"] == 3
    assert summary["first_sample"] == summary["last_sample"] == "2018-07-04"
    text = gloria.markdown(summary)
    assert "GLORIA lab truth (out of sample)" in text and "Lake Erie is left out" in text
    assert "NOAA" not in text.split("Source:")[-1]


@pytest.fixture(scope="module")
def bundled():
    if not list(gloria.CUTS_DIR.glob("*.npz")):
        pytest.skip("no GLORIA match-ups bundled")
    matchups = gloria.evaluate()
    return matchups, gloria.summarise(matchups)


def test_every_bundled_matchup_is_a_selected_inland_sample(bundled):
    matchups, summary = bundled
    ids = {s.gloria_id: s for s in gloria.load_samples()}
    for m in matchups:
        sample = ids[m.name.split("_", 1)[1]]
        assert sample.water_body in {"lake", "river"}
        assert not gloria.in_lake_erie(sample.lat, sample.lon)
        assert m.chla == sample.chla
    assert summary["overall"]["n"] == len(matchups)
    json.dumps(summary, allow_nan=False)


def test_verified_publishes_the_out_of_sample_check(client, bundled):
    matchups, _ = bundled
    lab = client.get("/api/v1/verified").json()["lab_truth_out_of_sample"]
    assert lab["overall"]["n"] == len(matchups)
    assert lab["licence"] == "CC BY 4.0" and lab["url"].endswith("948492")
    assert sum(b["n"] for b in lab["by_region"].values()) == len(matchups)


def test_without_its_sample_list_the_block_is_left_out_not_an_error(tmp_path, monkeypatch):
    from app.services import verification

    monkeypatch.setattr(gloria, "SAMPLES_FILE", tmp_path / "missing.csv")
    verification.out_of_sample_snapshot.cache_clear()
    try:
        assert verification.out_of_sample_snapshot() is None
    finally:
        verification.out_of_sample_snapshot.cache_clear()
