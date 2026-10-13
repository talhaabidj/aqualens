"""Tests for the Earth Truth foundation: SceneCut format, golden data, invariants, harness.

All offline. The harness tests use synthetic scenes so they assert the
*mechanics* (what gets flagged), not the current state of production science;
the real-scene verdicts are produced by the ``earth-truth`` CI job.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest
from affine import Affine
from rasterio.crs import CRS

from app.science import invariants as inv
from app.science.earth_truth import DEFAULT_TOLERANCE, SiteResult, compare, evaluate_site
from app.science.golden import GOLDEN_DIR, Site, load_sites, verify
from app.science.scene import ALL_BANDS, Grid, SceneCut
from app.services.satellite.planetary_provider import bandstack_from_cut

UTM17 = CRS.from_epsg(32617)


def _site(kind: str = "water") -> Site:
    return Site(
        id="synthetic",
        name="synthetic",
        lon=-81.8,
        lat=41.9,
        window="",
        kind=kind,
        roles=("invariants", "regression"),
    )


def _synthetic_cut(*, dark_water: bool = True, offset_dn: int = 0, size: int = 40) -> SceneCut:
    """A square of open water on 10 m and 20 m grids around (-81.8, 41.9)."""
    x0, y0 = 566_000.0, 4_639_000.0  # UTM 17N, inside the AOI below
    site = _site()
    geometry = site.geometry
    water_dn = {
        "B02": 300,
        "B03": 400,
        "B04": 250,
        "B05": 220,
        "B08": 80 if dark_water else 900,
        "B11": 50,
    }
    dn, grids = {}, {}
    for band in ALL_BANDS:
        res = 20.0 if band in {"B05", "B11", "SCL"} else 10.0
        n = size // 2 if res == 20.0 else size
        value = 6 if band == "SCL" else water_dn[band] + offset_dn
        dn[band] = np.full((n, n), value, dtype=np.uint16)
        grids[band] = Grid(shape=(n, n), transform=Affine(res, 0, x0, 0, -res, y0), crs=UTM17)
    # Make the AOI polygon cover the whole synthetic window.
    from rasterio.warp import transform_geom

    ring_utm = [
        [x0, y0],
        [x0 + size * 10, y0],
        [x0 + size * 10, y0 - size * 10],
        [x0, y0 - size * 10],
        [x0, y0],
    ]
    geometry = transform_geom(UTM17, "EPSG:4326", {"type": "Polygon", "coordinates": [ring_utm]})
    props = {
        "datetime": "2025-09-30T16:21:11Z",
        "s2:processing_baseline": "05.11" if offset_dn else "03.00",
    }
    return SceneCut(item_id="synthetic", properties=props, geometry=geometry, dn=dn, grids=grids)


# ------------------------------------------------------------------ SceneCut
def test_scenecut_roundtrip_and_digest(tmp_path):
    cut = _synthetic_cut()
    cut.save(tmp_path / "s")
    loaded = SceneCut.load(tmp_path / "s")
    assert loaded.digest() == cut.digest()
    assert loaded.grids["B05"].transform == cut.grids["B05"].transform
    assert loaded.grids["B02"].crs == UTM17


def test_scenecut_detects_tampering(tmp_path):
    cut = _synthetic_cut()
    cut.save(tmp_path / "s")
    sidecar = tmp_path / "s.json"
    data = json.loads(sidecar.read_text())
    data["sha256"] = "0" * 64
    sidecar.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="SHA-256"):
        SceneCut.load(tmp_path / "s")


# ------------------------------------------------------------------ golden data
def test_every_golden_scene_is_intact():
    assert verify() == []


def test_golden_set_covers_controls_and_baselines():
    sites = load_sites()
    kinds = {s.kind for s in sites}
    assert {"water", "land", "urban", "river"} <= kinds
    have = {p.stem for p in GOLDEN_DIR.glob("*.npz")}
    assert {s.id for s in sites} == have, "every site in sites.toml must have a golden scene"
    baselines = {
        SceneCut.load(GOLDEN_DIR / s.id, verify=False).properties["s2:processing_baseline"]
        for s in sites
    }
    assert any(b < "04.00" for b in baselines) and any(b >= "04.00" for b in baselines)


# ------------------------------------------------------------------ invariants
def test_dark_water_invariants_pass_and_fail():
    water = np.ones((10, 10), dtype=bool)
    assert inv.dark_water_nir(np.full((10, 10), 0.01, np.float32), water).passed
    assert not inv.dark_water_nir(np.full((10, 10), 0.11, np.float32), water).passed
    assert inv.dark_water_swir(np.full((10, 10), 0.005, np.float32), water).passed
    assert not inv.dark_water_swir(np.full((10, 10), 0.10, np.float32), water).passed


def test_invariants_skip_without_enough_water():
    res = inv.dark_water_nir(np.zeros((3, 3), np.float32), np.ones((3, 3), dtype=bool))
    assert res.passed and res.detail.startswith("skipped")


def test_reflectance_bounds_and_land_control():
    valid = np.ones((5, 5), dtype=bool)
    ok = {"nir": np.full((5, 5), 0.2, np.float32)}
    bad = {"nir": np.full((5, 5), 1.7, np.float32)}
    assert inv.reflectance_bounds(ok, valid).passed
    assert not inv.reflectance_bounds(bad, valid).passed
    assert inv.land_control(0.01).passed and not inv.land_control(0.6).passed


def test_cross_baseline_invariant():
    assert inv.cross_baseline_nir(0.008, 0.010).passed
    assert not inv.cross_baseline_nir(0.008, 0.107).passed


# ------------------------------------------------------------------ harness
def test_harness_flags_an_uncorrected_offset():
    """+1000 DN (ESA's post-2022 offset) left in the data must trip the NIR invariant."""
    clean = evaluate_site(_site(), _synthetic_cut(offset_dn=0))
    shifted = evaluate_site(_site(), _synthetic_cut(offset_dn=1000))
    nir = {r.name: r for r in clean.invariants}["dark_water_nir_p10"]
    assert nir.passed, nir
    nir_shifted = {r.name: r for r in shifted.invariants}["dark_water_nir_p10"]
    assert not nir_shifted.passed and nir_shifted.value > 0.1


def test_harness_regression_compare():
    res = evaluate_site(_site(), _synthetic_cut())
    approved = {
        "indices": res.outputs()["indices"],
        "water_fraction": res.outputs()["water_fraction"],
        "score": res.outputs()["score"],
        "level": res.outputs()["level"],
    }
    assert compare(res, approved, DEFAULT_TOLERANCE) == []
    moved = {**approved, "score": approved["score"] + 5.0}
    assert any(m.startswith("score") for m in compare(res, moved, DEFAULT_TOLERANCE))
    assert compare(res, None, DEFAULT_TOLERANCE) == ["no approved expectation for this site"]


def test_bandstack_from_cut_shapes_and_validity():
    stack = bandstack_from_cut(_synthetic_cut())
    assert stack.nir.shape == stack.red_edge.shape == (40, 40)
    assert stack.valid_mask.any()
    assert math.isclose(float(np.nanmedian(stack.green)), 0.04, rel_tol=1e-6)


def test_site_result_outputs_are_json_safe():
    res = evaluate_site(_site(), _synthetic_cut())
    assert isinstance(res, SiteResult)
    json.dumps(res.outputs())
