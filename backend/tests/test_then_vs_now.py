"""Then versus now: the May science taken from history, run apart, judged by today's checks."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from app.science import then_vs_now as tvn
from tests.test_science_foundation import _site, _synthetic_cut

# A stand-in for the May tree with the same module layout and call surface. The model files
# import things that do not exist here, as the real ones import database tables: the check must
# take only the enums out of them.
MAY_TREE = {
    "app/services/satellite/base.py": (
        "from dataclasses import dataclass\n\nimport numpy as np\n\n\n"
        "@dataclass(slots=True)\nclass BandStack:\n"
        "    blue: np.ndarray\n    green: np.ndarray\n    red: np.ndarray\n"
        "    red_edge: np.ndarray\n    nir: np.ndarray\n    swir: np.ndarray\n    valid_mask: np.ndarray\n"
    ),
    "app/services/indices.py": (
        "from dataclasses import dataclass\n\nimport numpy as np\n\n"
        "from app.models.spectral_index import IndexName\n"
        "from app.services.satellite.base import BandStack\n\n\n"
        "@dataclass\nclass IndexAggregate:\n    name: IndexName\n    value: float\n\n\n"
        "@dataclass\nclass IndexBundle:\n    aggregates: list\n    water_fraction: float\n\n\n"
        "def water_mask(stack: BandStack):\n"
        "    ndwi = (stack.green - stack.nir) / (stack.green + stack.nir)\n"
        "    return stack.valid_mask & np.isfinite(ndwi) & (ndwi > 0)\n\n\n"
        "def compute_all(stack: BandStack):\n"
        "    water = water_mask(stack)\n"
        "    ndci = (stack.red_edge - stack.red) / (stack.red_edge + stack.red)\n"
        "    value = float(np.nanmean(ndci[water])) if water.any() else 0.0\n"
        "    frac = float(water.sum() / max(int(stack.valid_mask.sum()), 1))\n"
        "    return IndexBundle([IndexAggregate(IndexName.NDCI, value)], frac)\n"
    ),
    "app/services/risk_model.py": (
        "from dataclasses import dataclass\n\n"
        "from app.models.evidence import FieldEvidence, Odor, WaterColor\n"
        "from app.models.risk_assessment import RiskLevel, Urgency\n"
        "from app.models.spectral_index import IndexName\n\n\n"
        "@dataclass\nclass RiskScore:\n    score: float\n    level: RiskLevel\n\n\n"
        "def score_risk(indices, evidence=()):\n"
        "    ndci = next((a.value for a in indices if a.name is IndexName.NDCI), 0.0)\n"
        "    score = max(0.0, min(1.0, 0.5 + ndci))\n"
        "    return RiskScore(score, RiskLevel.HIGH if score > 0.66 else RiskLevel.LOW)\n"
    ),
    "app/models/spectral_index.py": (
        "from enum import StrEnum\n\nfrom app.models.base import IDMixin\n\n\n"
        "class IndexName(StrEnum):\n    NDCI = 'NDCI'\n\n\n"
        "class SpectralIndex(IDMixin):\n    pass\n"
    ),
    "app/models/risk_assessment.py": (
        "from enum import StrEnum\n\nfrom app.models.base import IDMixin\n\n\n"
        "class RiskLevel(StrEnum):\n    LOW = 'low'\n    MEDIUM = 'medium'\n    HIGH = 'high'\n\n\n"
        "class Urgency(StrEnum):\n    ROUTINE = 'routine'\n\n\n"
        "class RiskAssessment(IDMixin):\n    pass\n"
    ),
    "app/models/evidence.py": (
        "from enum import StrEnum\n\nfrom app.models.base import IDMixin\n\n\n"
        "class WaterColor(StrEnum):\n    CLEAR = 'clear'\n\n\n"
        "class Odor(StrEnum):\n    NONE = 'none'\n\n\n"
        "class FieldEvidence(IDMixin):\n    pass\n"
    ),
    "app/services/satellite/planetary_provider.py": (
        "import numpy as np\n\n\n"
        "def _resize_nearest(arr, shape):\n"
        "    rows, cols = shape\n    src_rows, src_cols = arr.shape\n"
        "    row_idx = np.linspace(0, src_rows - 1, rows).astype(int)\n"
        "    col_idx = np.linspace(0, src_cols - 1, cols).astype(int)\n"
        "    return arr[np.ix_(row_idx, col_idx)]\n"
    ),
}


def _show(path: str) -> str:
    return MAY_TREE[path]


def _package(tmp_path: Path) -> Path:
    package = tmp_path / "may"
    tvn.materialise(_show, package)
    return package


def _saved_cut(tmp_path: Path, **kw) -> Path:
    base = tmp_path / "cuts" / "synthetic"
    _synthetic_cut(**kw).save(base)
    return base


def test_extract_classes_takes_only_the_named_classes():
    code = tvn.extract_classes(MAY_TREE["app/models/risk_assessment.py"], ["RiskLevel", "Urgency"])
    assert "class RiskLevel(StrEnum)" in code and "class Urgency(StrEnum)" in code
    assert "RiskAssessment" not in code and "IDMixin" not in code
    with pytest.raises(ValueError, match="Missing"):
        tvn.extract_classes(MAY_TREE["app/models/evidence.py"], ["Missing"])


def test_materialise_writes_the_code_verbatim_and_the_enums_without_their_tables(tmp_path):
    package = _package(tmp_path)
    pieces = tvn.materialise(_show, package)
    for rel in tvn.VERBATIM:
        assert (package / rel).read_text() == MAY_TREE[rel]
        assert pieces[rel] == tvn._hash(MAY_TREE[rel])
    for rel in tvn.ENUMS:
        text = (package / rel).read_text()
        assert "app.models.base" not in text and "StrEnum" in text
    evidence = (package / "app/models/evidence.py").read_text()
    assert "class FieldEvidence:" in evidence and "IDMixin" not in evidence
    assert "_resize_nearest" in (package / "app/services/satellite/may_resample.py").read_text()
    for rel in tvn.PACKAGES:
        assert (package / rel / "__init__.py").exists()


def test_the_may_conversion_adds_no_offset_and_todays_checks_see_it(tmp_path):
    package = _package(tmp_path)
    base = _saved_cut(tmp_path, offset_dn=1000, baseline="05.11")
    (result,) = tvn.run_may(package, [base], tmp_path / "out")
    assert result["baseline"] == "05.11" and result["level"] in {"low", "high"}
    assert "NDCI" in result["indices"]
    arrays = tvn.load_arrays(tmp_path / "out", "synthetic")
    # DN 1080 / 10 000 with no offset: the water reads 0.108 in NIR, ten times the dark-water limit.
    assert arrays["water"].any()
    assert tvn.nir_p10(arrays) == pytest.approx(0.108, abs=1e-3)
    from app.science.scene import SceneCut

    checks = tvn.checks_on(_site(), SceneCut.load(base), arrays, result["water_fraction"])
    failed = {c.name for c in checks if not c.passed}
    assert "dark_water_nir_p10" in failed and "water_swir_p50" in failed


def test_todays_checks_pass_the_may_code_on_a_pre_offset_scene(tmp_path):
    package = _package(tmp_path)
    base = _saved_cut(tmp_path, offset_dn=0, baseline="03.00")
    (result,) = tvn.run_may(package, [base], tmp_path / "out")
    arrays = tvn.load_arrays(tmp_path / "out", "synthetic")
    assert tvn.nir_p10(arrays) == pytest.approx(0.008, abs=1e-3)
    from app.science.scene import SceneCut

    checks = tvn.checks_on(_site(), SceneCut.load(base), arrays, result["water_fraction"])
    assert all(c.passed for c in checks), [c.name for c in checks if not c.passed]
    assert {"reflectance_in_range", "dark_water_nir_p10", "water_swir_p50"} <= {
        c.name for c in checks
    }


def test_the_20m_bands_are_resampled_by_the_may_resampler(tmp_path):
    package = _package(tmp_path)
    base = _saved_cut(tmp_path, size=40)
    tvn.run_may(package, [base], tmp_path / "out")
    arrays = tvn.load_arrays(tmp_path / "out", "synthetic")
    assert arrays["swir"].shape == arrays["nir"].shape == (40, 40)
    assert np.isfinite(arrays["swir"]).all()


def test_run_may_reports_a_child_that_cannot_run(tmp_path):
    (tmp_path / "empty").mkdir()
    base = _saved_cut(tmp_path)
    with pytest.raises(RuntimeError, match="the May code failed"):
        tvn.run_may(tmp_path / "empty", [base], tmp_path / "out")


def test_markdown_states_the_totals_and_what_ran():
    earth = {
        "scenes": 1,
        "then": {"checks": 4, "failed": 2, "cross_baseline": []},
        "now": {"checks": 4, "failed": 0, "cross_baseline": []},
        "level_changed": 1,
        "rows": [
            {
                "name": "Synthetic lake",
                "baseline": "05.11",
                "then": {"score": 35.0, "level": "medium", "failed": ["dark_water_nir_p10"]},
                "now": {"score": 16.5, "level": "low", "confidence": "high", "failed": []},
            }
        ],
    }
    report = tvn.build_report("4f20005", {"app/services/indices.py": "abc"}, earth, {"n": 0})
    text = tvn.markdown(report)
    assert "**2 of 4** physics checks fail on 1 scenes" in text
    assert "Now: 0 of 4 fail." in text
    assert (
        "| Synthetic lake | 05.11 | 35.0 (medium) | dark_water_nir_p10 | 16.5 (low; high) | none |"
        in text
    )
    assert "`app/services/indices.py`: sha256 abc" in text
    assert "NOAA" not in text


def _has_may_commit() -> bool:
    done = subprocess.run(
        ["git", "-C", str(tvn.REPO_DIR), "cat-file", "-e", f"{tvn.MAY_REF}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    return done.returncode == 0


@pytest.mark.skipif(not _has_may_commit(), reason="the May commit is not in this clone's history")
def test_the_real_may_code_runs_from_history(tmp_path):
    package = tmp_path / "may"
    pieces = tvn.materialise(tvn.git_show(), package)
    assert set(tvn.VERBATIM) <= set(pieces)
    base = _saved_cut(tmp_path, offset_dn=1000, baseline="05.11")
    (result,) = tvn.run_may(package, [base], tmp_path / "out")
    assert result["level"] in {"low", "medium", "high"}
    assert set(result["indices"]) >= {"NDWI", "MNDWI", "NDCI", "NDTI", "NDVI"}
    assert tvn.nir_p10(tvn.load_arrays(tmp_path / "out", "synthetic")) == pytest.approx(
        0.108, abs=1e-3
    )


# ------------------------------------------------------------- end to end, with small fakes


def _sites():
    from app.science.golden import Site

    return [
        Site("erie_central_2021", "before", -81.8, 41.9, "", "water", ("invariants", "regression")),
        Site("erie_central_2025", "after", -81.8, 41.9, "", "water", ("invariants", "regression")),
        Site("farmland", "a field", -81.8, 41.9, "", "land", ("invariants",)),
    ]


def _golden(tmp_path: Path) -> Path:
    cuts = tmp_path / "golden"
    _synthetic_cut(offset_dn=0, baseline="03.00").save(cuts / "erie_central_2021")
    _synthetic_cut(offset_dn=1000, baseline="05.11").save(cuts / "erie_central_2025")
    _synthetic_cut(offset_dn=1000, baseline="05.11", dark_water=False).save(cuts / "farmland")
    return cuts


def _noaa_cuts(tmp_path: Path) -> list:
    """Six match-ups on one scene, the red edge nudged so NDCI varies with the lab value."""
    from app.science import noaa

    cuts, rows = tmp_path / "noaa", []
    for i, (chla, mc) in enumerate(
        [(3, None), (8, 1.0), (14, None), (20, 9.0), (30, 12.0), (50, None)]
    ):
        cut = _synthetic_cut(offset_dn=1000, baseline="05.11")
        cut.dn["B05"][:] = 220 + 1000 + 40 * i
        name = f"2024-08-{10 + i:02d}_WE2"
        cut.save(cuts / name)
        rows.append(
            noaa.MatchUp(
                name,
                cut.item_id,
                "05.11",
                noaa.baseline_era("05.11"),
                float(chla),
                mc,
                0.1 * i,
                10.0 * i,
                "low" if i < 3 else "high",
            )
        )
    return [cuts, rows]


def _fake_world(tmp_path: Path, monkeypatch) -> None:
    from app.science import earth_truth, noaa

    golden = _golden(tmp_path)
    noaa_dir, rows = _noaa_cuts(tmp_path)
    real_run = earth_truth.run
    monkeypatch.setattr(tvn, "load_sites", _sites)
    monkeypatch.setattr(earth_truth, "load_sites", _sites)
    monkeypatch.setattr(tvn, "GOLDEN_DIR", golden)
    monkeypatch.setattr(earth_truth, "run", lambda: real_run(golden))
    monkeypatch.setattr(noaa, "CUTS_DIR", noaa_dir)
    monkeypatch.setattr(noaa, "evaluate", lambda: rows)


def test_run_end_to_end_reports_both_blocks(tmp_path, monkeypatch):
    _fake_world(tmp_path, monkeypatch)
    report = tvn.run("deadbeefcafe", _show, tmp_path / "report")
    assert (tmp_path / "report" / "report.json").exists()
    text = (tmp_path / "report" / "summary.md").read_text()
    earth = report["earth_truth"]
    assert earth["scenes"] == 3 and earth["then"]["checks"] == earth["now"]["checks"]
    # The post-2022 lake under the May code: NIR 0.108, the dark-water checks fail; before 2022 they pass.
    by_site = {row["site"]: row for row in earth["rows"]}
    assert "dark_water_nir_p10" in by_site["erie_central_2025"]["then"]["failed"]
    assert by_site["erie_central_2021"]["then"]["failed"] == []
    assert by_site["farmland"]["now"]["confidence"]
    (cross,) = earth["then"]["cross_baseline"]
    assert cross["passed"] is False and cross["value"] == pytest.approx(0.1, abs=0.01)
    assert report["noaa"]["n"] == 6 and report["noaa"]["then"]["overall"]["n"] == 6
    assert "spearman_rho" in report["noaa"]["then"]["overall"]
    assert "## NOAA lab truth (6 match-ups)" in text and "Cross-baseline" in text
    assert (
        "| Level in the lab's WHO band |" in text
        and "### 04.00 onwards (offset) (6 match-ups)" in text
    )
    assert "(low; " in text or "(medium; " in text or "(high; " in text


def test_main_writes_the_report_and_returns_zero(tmp_path, monkeypatch, capsys):
    _fake_world(tmp_path, monkeypatch)
    monkeypatch.setattr(tvn, "git_show", lambda ref: _show)
    assert tvn.main(["--report-dir", str(tmp_path / "r"), "--ref", "deadbeef"]) == 0
    assert "Then versus now" in capsys.readouterr().out
    assert (tmp_path / "r" / "summary.md").exists()


def test_main_returns_one_when_history_cannot_be_read(tmp_path, capsys):
    assert tvn.main(["--report-dir", str(tmp_path / "r"), "--ref", "0" * 40]) == 1
    assert "then-vs-now: git show 0000000" in capsys.readouterr().err
    assert not (tmp_path / "r").exists()


def test_git_show_raises_on_a_missing_path():
    with pytest.raises(RuntimeError, match="git show"):
        tvn.git_show("HEAD")("app/does_not_exist.py")
