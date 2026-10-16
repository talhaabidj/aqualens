"""NOAA lab truth: parsing every NCEI vintage, the statistics, match-up rules and the report."""

from __future__ import annotations

import json
from datetime import date

import numpy as np
import pytest

from app.science import noaa
from app.science.golden import GOLDEN_DIR
from app.science.scene import SceneCut

OLD = (
    "Date,Site,Sample Depth (category),Latitude (decimal deg),Longitude (decimal deg),"
    "Particulate Microcystin (�g/L),Extracted Chlorophyll a (�g/L)\n"
    "5/15/2012,WE2,Surface,41.0127,-83.0055,<0.1,3.67\n"
    "5/15/2012,WE2,Bottom,41.0127,-83.0055,0.3,4.0\n"
    "5/16/2012,WE4,Surface,,,1.0,2.0\n"
    ",,,,,,\n"
)
NEW = (
    "date,station_name,sample_depth_category,lat,lon,particulate_microcystin,extracted_chla\n"
    "8/1/2022,WE12,Surface,41.7,-83.2,12.5,48.1\n"
    "8/1/2022,WE13,surface,41.75,-83.15,,\n"
)


def test_reads_both_ncei_vintages_surface_only():
    old = noaa.read_ncei_csv(OLD, "0187718")
    assert len(old) == 1  # bottom sample dropped, missing position dropped, blank row ignored
    s = old[0]
    assert (s.date, s.station, s.chla, s.microcystin, s.microcystin_below_detection) == (
        date(2012, 5, 15), "WE2", 3.67, 0.05, True)  # fmt: skip
    new = noaa.read_ncei_csv(NEW, "0292222")
    assert [(s.station, s.chla, s.microcystin) for s in new] == [
        ("WE12", 48.1, 12.5),
        ("WE13", None, None),
    ]


def test_samples_round_trip(tmp_path):
    samples = noaa.read_ncei_csv(OLD, "a") + noaa.read_ncei_csv(NEW, "b")
    noaa.write_samples(samples, tmp_path / "s.csv")
    assert sorted(noaa.load_samples(tmp_path / "s.csv"), key=lambda s: s.station) == sorted(
        samples, key=lambda s: s.station
    )


def test_ranks_and_spearman_hand_checked():
    assert noaa.ranks(np.array([10, 20, 20, 5])).tolist() == [2.0, 3.5, 3.5, 1.0]
    x = np.array([1, 2, 3, 4, 5])
    assert noaa.spearman(x, x**3) == pytest.approx(1.0)
    assert noaa.spearman(x, -x) == pytest.approx(-1.0)
    # Textbook example: d = (0, 2, -1, -1, 0) -> rho = 1 - 6*6/(5*24) = 0.7
    assert noaa.spearman(np.array([1, 2, 3, 4, 5]), np.array([1, 4, 2, 3, 5])) == pytest.approx(0.7)


def test_bootstrap_interval_is_reproducible_and_brackets_rho():
    rng = np.random.default_rng(1)
    x = rng.normal(size=60)
    y = x + rng.normal(scale=0.7, size=60)
    lo, hi = noaa.spearman_ci(x, y)
    assert (lo, hi) == noaa.spearman_ci(x, y)
    assert lo < noaa.spearman(x, y) < hi


def test_clear_water_rule():
    water = np.full((8, 8), 6, np.uint16)
    assert noaa.clear_water(water)
    cloudy = water.copy()
    cloudy[0, 0] = 9
    assert not noaa.clear_water(cloudy)
    shore = water.copy()
    shore[:5] = 5  # mostly not water
    assert not noaa.clear_water(shore)
    assert not noaa.clear_water(np.zeros((8, 8), np.uint16))


@pytest.mark.parametrize(
    ("baseline", "era"),
    [
        ("02.12", "before 04.00"),
        ("03.00", "before 04.00"),
        ("04.00", "04.00 onwards (offset)"),
        ("05.11", "04.00 onwards (offset)"),
        (None, "unknown"),
    ],
)
def test_baseline_era(baseline, era):
    assert noaa.baseline_era(baseline) == era


def test_station_square_is_about_150_m():
    ring = noaa.station_square(41.8, -83.2)["coordinates"][0]
    lat_span_m = (ring[2][1] - ring[0][1]) * 111_320
    lon_span_m = (ring[1][0] - ring[0][0]) * 111_320 * np.cos(np.radians(41.8))
    assert 145 < lat_span_m < 155 and 145 < lon_span_m < 155


def _matchup(i, era, chla, ndci, mc=None, level="low"):
    return noaa.MatchUp(f"m{i}", "item", "02.12", era, chla, mc, ndci, 30.0, level)


def test_summary_by_era_and_epa_criterion():
    rows = [_matchup(i, "before 04.00", c, c / 100) for i, c in enumerate([1, 5, 10, 20, 40, 80])]
    rows += [_matchup(9, "04.00 onwards (offset)", 50, 0.1, mc=12.0, level="medium"),
             _matchup(10, "04.00 onwards (offset)", 3, 0.2, mc=9.0, level="low")]  # fmt: skip
    summary = noaa.summarise(rows)
    assert summary["by_era"]["before 04.00"]["spearman_rho"] == 1.0
    offset_era = summary["by_era"]["04.00 onwards (offset)"]
    assert {k: offset_era[k] for k in ("n", "microcystin_at_or_above_epa", "of_those_flagged_medium_or_high")} == {
        "n": 2, "microcystin_at_or_above_epa": 2, "of_those_flagged_medium_or_high": 1}  # fmt: skip
    text = noaa.markdown(summary)
    assert "| before 04.00 | 6 | +1.00" in text and "n too small" in text and "1 of 2" in text


def test_evaluate_runs_production_science_on_frozen_cuts(tmp_path):
    source = GOLDEN_DIR / "erie_west_2021"
    cut = SceneCut.load(source)
    cut.meta = {"sample": {"chla": 12.3, "microcystin": 0.4}}
    cut.save(tmp_path / "2021-08-02_WE2")
    [m] = noaa.evaluate(tmp_path)
    assert m.name == "2021-08-02_WE2" and m.chla == 12.3 and m.era == "before 04.00"
    assert -1 <= m.ndci <= 1 and m.level in {"low", "medium", "high"}


def test_check_command_writes_report_and_metrics(tmp_path, monkeypatch):
    cut = SceneCut.load(GOLDEN_DIR / "erie_west_2021")
    cuts = tmp_path / "cuts"
    for i, chla in enumerate([2.0, 8.0, 15.0, 30.0, 60.0]):
        cut.meta = {"sample": {"chla": chla, "microcystin": None}}
        cut.save(cuts / f"2021-08-0{i + 1}_WE{i}")
    monkeypatch.setattr(noaa, "CUTS_DIR", cuts)
    out = tmp_path / "report"
    assert noaa.main(["check", "--report-dir", str(out)]) == 0
    report = json.loads((out / "report.json").read_text())
    assert report["summary"]["overall"]["n"] == 5 and len(report["matchups"]) == 5
    assert (out / "metrics.txt").read_text().startswith("noaa_matchups 5\n")
    assert "NOAA lab truth" in (out / "summary.md").read_text()


def test_published_chla_formula_and_who_bands():
    # Mishra & Mishra (2012): 14.039 + 86.115*x + 194.325*x^2
    assert noaa.estimate_chla(np.array([0.0]))[0] == pytest.approx(14.039)
    assert noaa.estimate_chla(np.array([0.1]))[0] == pytest.approx(14.039 + 8.6115 + 1.94325)
    vertex = noaa.estimate_chla(np.array([-86.115 / (2 * 194.325)]))[0]
    assert vertex == pytest.approx(14.039 - 86.115**2 / (4 * 194.325))  # ~4.5 µg/L
    assert noaa.estimate_chla(np.array([-0.5]))[0] == pytest.approx(vertex)  # no U-turn below it
    assert noaa.who_band(np.array([3.0, 12.0, 23.9, 24.0, 80.0])).tolist() == [0, 1, 1, 2, 2]


def test_summary_reports_chla_estimate_error():
    rows = [_matchup(i, "before 04.00", chla, ndci) for i, (chla, ndci) in
            enumerate([(14.0, 0.0), (25.0, 0.1), (40.0, 0.2), (5.0, -0.1), (60.0, 0.3)])]  # fmt: skip
    est = noaa.summarise(rows)["overall"]["chla_estimate"]
    assert set(est) == {"median_abs_error_ug_l", "median_bias_ug_l", "who_band_agreement"}
    assert 0 <= est["who_band_agreement"] <= 1
    assert "Median absolute error" in noaa.markdown(noaa.summarise(rows))


def test_summary_reports_the_public_level_against_the_lab_band_and_its_false_alarms():
    # lab chlorophyll-a and the level AquaLens gave: two at alert level 1+ (one flagged),
    # three below it (one flagged anyway); the level is in the lab's band for 3 of 5.
    cases = [(30.0, "high"), (15.0, "low"), (5.0, "low"), (8.0, "medium"), (2.0, "low")]
    rows = [_matchup(i, "before 04.00", c, 0.0, level=lv) for i, (c, lv) in enumerate(cases)]
    summary = noaa.summarise(rows)
    assert summary["overall"]["risk_level"] == {
        "who_band_agreement": 0.6,
        "alert_level_1_or_above": 2,
        "of_those_flagged_medium_or_high": 1,
        "below_alert_level_1": 3,
        "of_those_flagged_medium_or_high_anyway": 1,
        "alert_precision": 0.5,  # 2 flagged, 1 at the alert level
        "alert_recall": 0.5,  # 2 at the alert level, 1 flagged
    }
    assert "| all | 60% | 1 of 2 | 1 of 3 | 50% | 50% |" in noaa.markdown(summary)
