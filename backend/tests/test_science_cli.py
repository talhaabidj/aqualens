"""The science command lines run offline on the bundled scenes and write what they promise."""

from __future__ import annotations

import json
import shutil

import numpy as np
import rasterio
from affine import Affine
from rasterio.warp import transform_geom

from app.science import earth_truth, fetch, golden, noaa, planner_calibration
from app.science.golden import load_sites
from tests.test_science_foundation import UTM17


def test_earth_truth_check_passes_and_writes_its_reports(tmp_path, monkeypatch, capsys):
    """The command's mechanics, against values baselined from this code.

    Whether the approved values (truth/expectations.json) still match the code is the earth-truth
    job's verdict: on a science merge request it exits 4 until the governed re-baseline lands, and
    the science gate refuses until then; on main it fails. A copy of that check here would fail the
    backend job on every science merge request before its re-baseline could run.
    """
    expectations = tmp_path / "expectations.json"
    shutil.copy(earth_truth.EXPECTATIONS_FILE, expectations)
    monkeypatch.setattr(earth_truth, "EXPECTATIONS_FILE", expectations)
    assert earth_truth.main(["baseline"]) == 0
    assert earth_truth.main(["check", "--report-dir", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["summary"]["status"] == "pass"
    assert report["summary"]["sites"] == len(load_sites())
    assert (tmp_path / "junit.xml").exists() and "Earth Truth" in capsys.readouterr().out


def test_earth_truth_baseline_and_known_write_only_to_the_given_files(tmp_path, monkeypatch):
    expectations, known = tmp_path / "expectations.json", tmp_path / "known.json"
    shutil.copy(earth_truth.EXPECTATIONS_FILE, expectations)
    monkeypatch.setattr(earth_truth, "EXPECTATIONS_FILE", expectations)
    monkeypatch.setattr(earth_truth, "KNOWN_VIOLATIONS_FILE", known)
    assert earth_truth.main(["baseline"]) == 0
    written = json.loads(expectations.read_text())
    assert set(written["sites"]) == {s.id for s in load_sites()}
    assert all("confidence" in v for v in written["sites"].values())
    assert earth_truth.main(["known"]) == 0
    assert json.loads(known.read_text()) == {"violations": {}}  # nothing fails today


def test_golden_verify_finds_every_file_intact(capsys):
    assert golden.main(["verify"]) == 0
    assert "0 problem(s)" in capsys.readouterr().out


def test_noaa_check_writes_the_lab_truth_report(tmp_path):
    assert noaa.main(["check", "--report-dir", str(tmp_path)]) == 0
    summary = json.loads((tmp_path / "report.json").read_text())["summary"]
    assert summary["overall"]["n"] >= 200
    assert "noaa_matchups" in (tmp_path / "metrics.txt").read_text()
    assert (tmp_path / "summary.md").read_text().startswith("#")


def test_planner_calibration_writes_the_constants_it_measured(tmp_path):
    assert planner_calibration.main(["--report-dir", str(tmp_path)]) == 0
    cal = json.loads((tmp_path / "planner_calibration.json").read_text())
    assert cal["sigma_at_look_points"] > 0 and cal["drift_points_per_day"] > 0
    assert "Drift" in (tmp_path / "planner_calibration.md").read_text()


def test_the_cog_window_reader_returns_the_aoi_window_and_its_grid(tmp_path):
    """fetch._read_window on a local GeoTIFF: same code path as a Planetary Computer COG."""
    x0, y0 = 566_000.0, 4_639_000.0
    path = tmp_path / "B04.tif"
    data = np.arange(40 * 40, dtype=np.uint16).reshape(40, 40)
    with rasterio.open(
        path, "w", driver="GTiff", height=40, width=40, count=1, dtype="uint16", crs=UTM17,
        transform=Affine(10.0, 0, x0, 0, -10.0, y0),
    ) as dst:  # fmt: skip
        dst.write(data, 1)
    ring = [[x0 + 100, y0 - 100], [x0 + 200, y0 - 100], [x0 + 200, y0 - 200], [x0 + 100, y0 - 200],
            [x0 + 100, y0 - 100]]  # fmt: skip
    geometry = transform_geom(UTM17, "EPSG:4326", {"type": "Polygon", "coordinates": [ring]})
    window, grid = fetch._read_window(str(path), fetch.geometry_bounds(geometry))
    assert 10 <= window.shape[0] <= 12 and 10 <= window.shape[1] <= 12  # 100 m at 10 m, plus edges
    assert grid.crs == UTM17 and grid.transform.a == 10.0
    row0 = round((y0 - grid.transform.f) / 10.0)
    col0 = round((grid.transform.c - x0) / 10.0)
    assert window[0, 0] == data[row0, col0]


def test_noaa_build_normalises_downloaded_files_and_records_their_hashes(tmp_path, monkeypatch):
    from tests.test_noaa import NEW, OLD

    for accession, text in (("0187718", OLD), ("0292222", NEW)):
        (tmp_path / "src" / accession).mkdir(parents=True)
        (tmp_path / "src" / accession / f"{accession}_results.csv").write_text(text)
    monkeypatch.setattr(noaa, "SAMPLES_FILE", tmp_path / "samples.csv")
    monkeypatch.setattr(noaa, "PROVENANCE_FILE", tmp_path / "provenance.json")
    samples = noaa.build(tmp_path / "src")
    assert samples and (tmp_path / "samples.csv").exists()
    prov = json.loads((tmp_path / "provenance.json").read_text())
    assert prov["doi"] == "10.25921/11da-3x54" and set(prov["accessions"]) == {
        "0187718",
        "0292222",
    }


def test_fetch_cut_reads_every_band_concurrently_into_a_scene_cut():
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from app.science.scene import ALL_BANDS, Grid

    seen = []

    def reader(href, bounds):
        seen.append(href)
        return np.full((2, 2), len(href), np.uint16), Grid(
            (2, 2), Affine(10, 0, 0, 0, -10, 0), UTM17
        )

    item = SimpleNamespace(
        id="S2X", properties={"s2:processing_baseline": "05.11"},
        assets={b: SimpleNamespace(href=f"https://cog/{b}.tif") for b in ALL_BANDS},
        datetime=datetime(2025, 8, 1, tzinfo=UTC),
    )  # fmt: skip
    geometry = {
        "type": "Polygon",
        "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
    }
    cut = fetch.fetch_cut(item, geometry, reader=reader)
    assert set(cut.dn) == set(ALL_BANDS) and sorted(seen) == sorted(
        f"https://cog/{b}.tif" for b in ALL_BANDS
    )
    assert cut.properties["datetime"].startswith("2025-08-01")


def test_benchmark_times_every_stage_on_the_reference_scenes(tmp_path):
    from app.science import benchmark

    assert benchmark.main(["--repeats", "1", "--report-dir", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "report.json").read_text())
    assert report["scenes"] == len(load_sites()) and report["passes"] == report["scenes"]
    assert set(report["stages"]) == {*benchmark.STAGES, "total"}
    assert all(0 < s["p50_ms"] <= s["p95_ms"] <= s["max_ms"] for s in report["stages"].values())
    metrics = (tmp_path / "metrics.txt").read_text()
    assert "science_total_p50_ms " in metrics and "science_confidence_p95_ms " in metrics
