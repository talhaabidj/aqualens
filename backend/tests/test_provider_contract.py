"""Offline tests for the data provider contract and its report in Upstream Watch."""

from __future__ import annotations

import struct
from typing import Any

import numpy as np
import pytest

from app.science import provider_contract as pc
from app.science import upstream_watch as uw
from app.science.upstream_watch import LiveResult, build_report, provider_issue_body
from app.services.satellite.planetary_provider import boa_add_offset_dn


def _tiff(nodata: str | None, *, big: bool = False, order: str = "<") -> bytes:
    """A minimal TIFF/BigTIFF header with an IFD of ImageWidth and, optionally, GDAL_NODATA."""
    bo = b"II" if order == "<" else b"MM"
    value = (nodata + "\x00").encode() if nodata is not None else b""
    tags = [(256, 3, 1, 10)]
    if big:
        head = bo + struct.pack(order + "HHHQ", 43, 8, 0, 16)
        entries_at, size, inline = 16 + 8, 20, 8
        n = len(tags) + (nodata is not None)
        value_at = entries_at + n * size + 8
        if nodata is not None:
            v = int.from_bytes(value.ljust(8, b"\x00"), "little" if order == "<" else "big")
            tags.append((42113, 2, len(value), v if len(value) <= inline else value_at))
        body = struct.pack(order + "Q", n)
        body += b"".join(struct.pack(order + "HHQQ", *t) for t in tags) + struct.pack(
            order + "Q", 0
        )
    else:
        head = bo + struct.pack(order + "HI", 42, 8)
        entries_at, size, inline = 8 + 2, 12, 4
        n = len(tags) + (nodata is not None)
        value_at = entries_at + n * size + 4
        if nodata is not None:
            if len(value) <= inline:
                v = int.from_bytes(value.ljust(4, b"\x00"), "little" if order == "<" else "big")
            else:
                v = value_at
            tags.append((42113, 2, len(value), v))
        body = struct.pack(order + "H", n)
        body += b"".join(struct.pack(order + "HHII", *t) for t in tags) + struct.pack(
            order + "I", 0
        )
    out = head + body
    if nodata is not None and len(value) > inline:
        out += value
    return out


@pytest.mark.parametrize("big", [False, True])
@pytest.mark.parametrize("order", ["<", ">"])
def test_gdal_nodata_reads_the_tag_or_reports_it_absent(big: bool, order: str) -> None:
    assert pc.gdal_nodata(_tiff("0", big=big, order=order)) == "0"
    assert pc.gdal_nodata(_tiff("-9999.5", big=big, order=order)) == "-9999.5"  # value out of line
    assert pc.gdal_nodata(_tiff(None, big=big, order=order)) is None


def test_gdal_nodata_rejects_what_is_not_a_tiff_header() -> None:
    with pytest.raises(ValueError):
        pc.gdal_nodata(b"<html>not found</html>")
    with pytest.raises(ValueError):
        pc.gdal_nodata(_tiff("0")[:12])  # cut inside the IFD


MTD_0513 = (
    """<?xml version="1.0"?>
<n1:Level-2A_User_Product xmlns:n1="https://psd-15.sentinel2.eo.esa.int/PSD/User_Product_Level-2A.xsd">
 <n1:General_Info><Product_Info><PROCESSING_BASELINE>05.13</PROCESSING_BASELINE></Product_Info>
  <Product_Image_Characteristics><QUANTIFICATION_VALUES_LIST>
   <BOA_QUANTIFICATION_VALUE unit="none">10000</BOA_QUANTIFICATION_VALUE></QUANTIFICATION_VALUES_LIST>
   <BOA_ADD_OFFSET_VALUES_LIST>"""
    + "".join(f'<BOA_ADD_OFFSET band_id="{i}">-1000</BOA_ADD_OFFSET>' for i in range(13))
    + """</BOA_ADD_OFFSET_VALUES_LIST></Product_Image_Characteristics></n1:General_Info>
</n1:Level-2A_User_Product>"""
)

MTD_0300 = """<?xml version="1.0"?>
<n1:Level-2A_User_Product xmlns:n1="https://psd-14.sentinel2.eo.esa.int/PSD/User_Product_Level-2A.xsd">
 <n1:General_Info><Product_Info><PROCESSING_BASELINE>03.00</PROCESSING_BASELINE></Product_Info>
 </n1:General_Info></n1:Level-2A_User_Product>"""


def test_product_metadata_gives_the_baseline_and_every_band_offset() -> None:
    new, old = pc.parse_product_metadata(MTD_0513), pc.parse_product_metadata(MTD_0300)
    assert new["baseline"] == "05.13" and len(new["offsets"]) == 13
    assert set(new["offsets"].values()) == {-1000}
    assert old == {"baseline": "03.00", "offsets": {}}


def test_offset_clause_passes_when_esa_and_aqualens_agree_on_both_sides_of_04_00() -> None:
    new = pc.parse_product_metadata(MTD_0513)["offsets"]
    applied_new = boa_add_offset_dn({"s2:processing_baseline": "05.13"})
    applied_old = boa_add_offset_dn({"s2:processing_baseline": "03.00"})
    assert pc.check_offset(applied_new, new).passed
    assert pc.check_offset(applied_old, {}).passed
    wrong = pc.check_offset(applied_old, new)  # a reprocessed copy labelled with an old baseline
    assert not wrong.passed and wrong.affects_aqualens and wrong.severity == pc.BREAK
    assert not pc.check_offset(applied_new, {}).passed


def test_baseline_clause_compares_the_catalogue_with_esa_metadata() -> None:
    assert pc.check_baseline("05.13", "05.13").passed
    bad = pc.check_baseline("04.00", "05.13")
    assert not bad.passed and bad.affects_aqualens
    assert not pc.check_baseline(None, "05.13").passed


def test_nodata_clause_names_each_band_without_the_tag() -> None:
    ok = pc.check_nodata_declared({"B04": "0", "B08": "0", "SCL": "0"})
    assert ok.passed and not ok.affects_aqualens
    bad = pc.check_nodata_declared({"B04": None, "B08": "0", "SCL": None})
    assert not bad.passed and bad.severity == pc.BREAK and not bad.affects_aqualens
    assert "B04 none" in bad.observed and "SCL none" in bad.observed
    assert not pc.check_nodata_declared({}).passed  # nothing read is not a pass


def test_unscored_clause_fails_only_when_an_empty_pixel_reached_scoring() -> None:
    zero = np.zeros((4, 4), dtype=bool)
    zero[0, :] = True
    valid = np.ones((4, 4), dtype=bool)
    valid[0, :] = False
    assert pc.check_nodata_unscored(zero, valid).passed
    valid[0, 0] = True
    leak = pc.check_nodata_unscored(zero, valid)
    assert not leak.passed and leak.affects_aqualens and leak.observed.startswith("1 of 4")


def test_the_production_conversion_never_scores_an_empty_pixel() -> None:
    """The guarantee behind ``nodata_pixels_unscored``, on the real production code path."""
    from app.science.golden import GOLDEN_DIR
    from app.science.scene import SceneCut
    from app.services.satellite.planetary_provider import align_to_grid, bandstack_from_cut

    cut = SceneCut.load(GOLDEN_DIR / "rawal_2025", verify=False)
    cut.dn["B04"] = cut.dn["B04"].copy()
    cut.dn["B04"][: cut.dn["B04"].shape[0] // 2, :] = 0  # half the red band is empty
    stack = bandstack_from_cut(cut)
    zero = align_to_grid(cut.dn["B04"] == 0, cut.grids["B04"], cut.target_grid, False)
    assert pc.check_nodata_unscored(np.asarray(zero, dtype=bool), stack.valid_mask).passed


def test_single_copy_and_published_scale_are_information_only() -> None:
    two = pc.check_single_copy({"S2A_new": "04.00", "S2A_old": "03.00"}, "S2A_new")
    assert not two.passed and two.severity == pc.INFO and "S2A_new" in two.detail
    assert pc.check_single_copy({"S2A": "05.13"}, "S2A").passed
    item = {"assets": {"B04": {}, "B08": {}}}
    gap = pc.check_scale_published(item)
    assert not gap.passed and gap.severity == pc.INFO and pc.UPSTREAM_OFFSET_ISSUE in gap.detail
    item = {
        "assets": {k: {"raster:bands": [{"scale": 1e-4, "offset": -0.1}]} for k in ("B04", "B08")}
    }
    assert pc.check_scale_published(item).passed
    assert pc.breaks([two, gap]) == []


# ---------------------------------------------------------------------- the report and the issue


def _result(site: str, checks: list[pc.ContractCheck], scene: str = "S2B_X") -> LiveResult:
    return LiveResult(site, scene, "2026-10-20", "05.13", 10.0, "low", [], contract=checks)


def _today() -> list[LiveResult]:
    nodata = pc.check_nodata_declared({"B04": None, "B08": None, "SCL": None})
    fine = pc.check_nodata_unscored(np.zeros(4, bool), np.ones(4, bool))
    gap = pc.check_scale_published({"assets": {}})
    return [
        _result("rawal", [nodata, fine, gap], "S2B_RAWAL"),
        _result("erie_central", [nodata, fine, gap], "S2C_ERIE"),
    ]


def test_a_provider_break_makes_the_contract_unhealthy_but_not_the_science() -> None:
    report = build_report(_today(), {"05.13": 3}, known={}, known_provider={})
    prov = report["provider"]
    assert report["healthy"]  # science invariants and baselines unchanged
    assert prov["checked"] and not prov["healthy"] and not prov["affects_aqualens"]
    assert prov["breaks"] == ["nodata_declared"] and prov["unknown_breaks"] == ["nodata_declared"]
    assert prov["fingerprint"] == uw.provider_fingerprint(["nodata_declared"])
    clause = next(c for c in prov["clauses"] if c["name"] == "nodata_declared")
    assert [f["scene"] for f in clause["failing"]] == ["S2B_RAWAL", "S2C_ERIE"]
    assert report["sites"][0]["contract"][0]["name"] == "nodata_declared"


def test_a_break_a_person_recorded_as_known_keeps_the_contract_healthy() -> None:
    known = {"nodata_declared": {"reason": "reported upstream", "issue": 1}}
    prov = build_report(_today(), {}, known={}, known_provider=known)["provider"]
    assert prov["healthy"] and prov["breaks"] == ["nodata_declared"]
    assert prov["unknown_breaks"] == [] and prov["fingerprint"] == ""
    assert prov["known"] == known


def test_information_clauses_and_unread_watch_runs_never_break_the_contract() -> None:
    gap = pc.check_scale_published({"assets": {}})
    prov = build_report([_result("rawal", [gap])], {}, known={}, known_provider={})["provider"]
    assert prov["healthy"] and prov["breaks"] == []
    empty = build_report([_result("rawal", [])], {}, known={}, known_provider={})["provider"]
    assert not empty["checked"] and empty["healthy"]


def test_an_empty_pixel_reaching_scoring_says_aqualens_is_affected() -> None:
    zero = np.array([True, False])
    leak = pc.check_nodata_unscored(zero, np.array([True, True]))
    report = build_report([_result("rawal", [leak])], {}, known={}, known_provider={})
    assert report["provider"]["affects_aqualens"]
    assert "Yes:" in provider_issue_body(report)


def test_the_provider_issue_is_evidence_with_a_facts_only_draft() -> None:
    body = provider_issue_body(build_report(_today(), {}, known={}, known_provider={}))
    assert "`nodata_declared`" in body and "2 of 2" in body and "`S2B_RAWAL`" in body
    assert "**Are AquaLens's results affected?** No." in body
    assert "on 2 of 2 lakes." in body
    assert "> - `nodata_declared`: expected GDAL_NODATA 0 on every band file" in body
    assert "watch_decisions.json" in body
    assert "(information)" in body  # the known upstream gap is shown, marked as information


class _Fake:
    def __init__(self, issues: list[dict[str, Any]]) -> None:
        self.issues, self.posts = issues, []

    def __call__(self, method: str, path: str, data: dict[str, Any] | None = None) -> Any:
        if method == "POST":
            self.posts.append((path, data or {}))
            return {"iid": 7, "web_url": "https://gitlab.example/issues/7"}
        return self.issues if "page=1" in path else []


def _wire(monkeypatch: pytest.MonkeyPatch, fake: _Fake) -> list[str]:
    goals: list[str] = []
    monkeypatch.setenv("CI_PROJECT_ID", "42")
    monkeypatch.setattr(uw, "_api", fake)
    monkeypatch.setattr(uw, "start_analyst", lambda pid, iid, goal=None: goals.append(goal) or "s")
    return goals


def test_the_provider_issue_is_filed_once_with_the_analyst_asked_to_review(monkeypatch) -> None:
    report = build_report(_today(), {}, known={}, known_provider={})
    fake = _Fake([])
    goals = _wire(monkeypatch, fake)
    assert uw.file_provider_issue(report) == "https://gitlab.example/issues/7"
    ((path, data),) = fake.posts
    assert path == "/projects/42/issues" and data["labels"] == "provider-contract,science"
    assert report["provider"]["fingerprint"] in data["description"]
    assert goals and "#7" in goals[0] and "Advisory only" in goals[0]


@pytest.mark.parametrize("state", ["opened", "closed"])
def test_a_provider_issue_with_the_same_breaks_is_never_filed_again(monkeypatch, state) -> None:
    report = build_report(_today(), {}, known={}, known_provider={})
    filed = {
        "iid": 3,
        "state": state,
        "web_url": "https://gitlab.example/issues/3",
        "description": provider_issue_body(report),
    }
    fake = _Fake([filed])
    goals = _wire(monkeypatch, fake)
    assert uw.file_provider_issue(report) == "https://gitlab.example/issues/3"
    assert fake.posts == [] and goals == []


def test_the_decisions_file_holds_only_reasoned_provider_decisions() -> None:
    names = {"baseline_matches_metadata", "offset_matches_baseline", "nodata_declared",
             "nodata_pixels_unscored"}  # fmt: skip
    for name, decision in uw.load_known_provider().items():
        assert name in names, name
        assert decision.get("reason") and decision.get("decided_by") and decision.get("date"), name


def test_without_the_scoring_check_the_issue_does_not_claim_aqualens_is_unaffected() -> None:
    nodata = pc.check_nodata_declared({"B04": None})
    report = build_report([_result("rawal", [nodata])], {}, known={}, known_provider={})
    assert "Not established" in provider_issue_body(report)


def test_a_band_whose_header_was_not_read_makes_the_nodata_clause_unread_not_a_pass() -> None:
    partial = pc.nodata_clause({"B04": "0"})  # B08 and SCL failed to read
    assert partial.unread and not partial.passed and "B08" in partial.detail
    assert pc.breaks([partial]) == []
    assert pc.nodata_clause({"B04": "0", "B08": "0", "SCL": "0"}).passed


def test_an_unread_clause_is_neither_counted_as_passing_nor_as_a_break() -> None:
    unread = pc._unread("nodata_pixels_unscored", RuntimeError("GitLab down"))
    nodata = pc.check_nodata_declared({"B04": None, "B08": None, "SCL": None})
    results = [_result("rawal", [nodata, unread]), _result("erie_central", [nodata, unread])]
    report = build_report(results, {}, known={}, known_provider={})
    clause = next(c for c in report["provider"]["clauses"] if c["name"] == "nodata_pixels_unscored")
    assert clause["passing"] == [] and clause["failing"] == []
    assert clause["unread"] == ["rawal", "erie_central"]
    assert report["provider"]["breaks"] == ["nodata_declared"]
    assert not report["provider"]["affects_aqualens"]
    body = provider_issue_body(report)
    assert "Not established" in body  # never "No" when the scoring check was not read
    assert "| `nodata_pixels_unscored` | — | 0 of 2 (2 not read) | — |" in body


def test_a_partly_read_scoring_check_says_how_many_lakes_were_not_read() -> None:
    fine = pc.check_nodata_unscored(np.zeros(4, bool), np.ones(4, bool))
    unread = pc._unread("nodata_pixels_unscored", RuntimeError("timeout"))
    nodata = pc.check_nodata_declared({"B04": None, "B08": None, "SCL": None})
    results = [_result("rawal", [nodata, fine]), _result("erie_central", [nodata, unread])]
    body = provider_issue_body(build_report(results, {}, known={}, known_provider={}))
    assert "on 1 of 2 lakes (1 not read)." in body


def test_the_issue_links_the_watch_report_when_the_job_is_known() -> None:
    report = build_report(_today(), {}, known={}, known_provider={})
    report["job_url"] = "https://gitlab.example/jobs/5"
    body = provider_issue_body(report)
    assert "https://gitlab.example/jobs/5/artifacts/file/reports/upstream-watch/report.json" in body


def test_a_clause_is_described_by_a_check_that_was_read_even_when_the_first_lake_was_not() -> None:
    unread = pc._unread("nodata_declared", RuntimeError("timeout"))
    nodata = pc.check_nodata_declared({"B04": None, "B08": None, "SCL": None})
    results = [_result("rawal", [unread]), _result("erie_central", [nodata])]
    report = build_report(results, {}, known={}, known_provider={})
    clause = next(c for c in report["provider"]["clauses"] if c["name"] == "nodata_declared")
    assert clause["expected"] == "GDAL_NODATA 0 on every band file"
    assert clause["unread"] == ["rawal"] and len(clause["failing"]) == 1
    assert "expected —" not in provider_issue_body(report)


def test_the_issue_says_when_no_lake_window_held_an_empty_pixel() -> None:
    body = provider_issue_body(build_report(_today(), {}, known={}, known_provider={}))
    assert "None of those lake windows held an empty pixel" in body
    assert "test_the_production_conversion_never_scores_an_empty_pixel" in body


def test_the_issue_counts_the_empty_pixels_that_were_masked() -> None:
    zero = np.array([True, True, False, False])
    masked = pc.check_nodata_unscored(zero, ~zero)  # 2 empty pixels, both masked
    nodata = pc.check_nodata_declared({"B04": None, "B08": None, "SCL": None})
    fine = pc.check_nodata_unscored(np.zeros(4, bool), np.ones(4, bool))
    results = [_result("rawal", [nodata, masked]), _result("erie_central", [nodata, fine])]
    report = build_report(results, {}, known={}, known_provider={})
    clause = next(c for c in report["provider"]["clauses"] if c["name"] == "nodata_pixels_unscored")
    assert clause["examined"] == 2 and clause["examined_lakes"] == ["rawal"]
    assert "1 of those lake windows held empty pixels (2 in total), and none reached scoring." in (
        provider_issue_body(report)
    )
    assert masked.examined == 2 and pc.check_scale_published({"assets": {}}).examined is None


def _sources(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "metadata": MTD_0513,
        "copies": {"S2B_X": "05.13"},
        **{band: _tiff(None) for band in pc.CONTRACT_BANDS},
    }
    return {**base, **over}


def _clauses(sources: dict[str, Any], zero: Any = None) -> dict[str, pc.ContractCheck]:
    props = {"s2:processing_baseline": "05.13"}
    z = np.zeros(4, bool) if zero is None else zero
    checks = pc.contract_from_sources(props, {"assets": {}}, "S2B_X", sources, z, np.ones(4, bool))
    return {c.name: c for c in checks}


def test_the_contract_is_built_from_what_was_read() -> None:
    c = _clauses(_sources())
    assert list(c) == [
        "baseline_matches_metadata",
        "offset_matches_baseline",
        "nodata_declared",
        "nodata_pixels_unscored",
        "one_copy_per_acquisition",
        "scale_offset_published",
    ]
    assert c["baseline_matches_metadata"].passed and c["offset_matches_baseline"].passed
    assert not c["nodata_declared"].passed and not c["nodata_declared"].unread
    assert c["nodata_pixels_unscored"].passed and c["one_copy_per_acquisition"].passed


def test_each_failed_read_makes_only_its_own_clauses_unread() -> None:
    meta = _clauses(_sources(metadata=TimeoutError("ESA metadata")))
    assert meta["baseline_matches_metadata"].unread and meta["offset_matches_baseline"].unread
    assert not meta["nodata_declared"].unread and meta["nodata_pixels_unscored"].passed
    header = _clauses(_sources(B08=ConnectionError("reset")))
    assert header["nodata_declared"].unread and "B08" in header["nodata_declared"].detail
    assert header["offset_matches_baseline"].passed
    copies = _clauses(_sources(copies=TimeoutError("STAC")))
    assert copies["one_copy_per_acquisition"].unread
    assert copies["one_copy_per_acquisition"].severity == pc.INFO
    mask = _clauses(_sources(), zero=ValueError("grid"))
    assert mask["nodata_pixels_unscored"].unread and mask["nodata_declared"].passed is False
    garbage = _clauses(_sources(SCL=b"<html>not a tiff</html>"))
    assert garbage["nodata_declared"].unread


class _Asset:
    def __init__(self, href: str) -> None:
        self.href = href


class _Item:
    def __init__(self, item_id: str) -> None:
        self.id = item_id
        self.assets = {
            k: _Asset(f"{item_id}/{k}") for k in ("product-metadata", *pc.CONTRACT_BANDS)
        }


def test_a_complete_read_is_reused_and_a_failed_one_is_read_again(monkeypatch) -> None:
    calls: list[str] = []
    fail = {"once": True}

    def text(href: str) -> str:
        calls.append(href)
        if href.startswith("S2_FLAKY") and fail["once"]:
            fail["once"] = False
            raise TimeoutError("transient")
        return MTD_0513

    def header(href: str) -> bytes:
        calls.append(href)
        return _tiff("0")

    monkeypatch.setattr(pc, "read_text", text)
    monkeypatch.setattr(pc, "read_header", header)
    monkeypatch.setattr(pc, "same_acquisition", lambda item, client: {item.id: "05.13"})
    pc._SOURCES.clear()
    good = _Item("S2_GOOD")
    assert pc.read_sources(good, None) is pc.read_sources(good, None)  # second lake reuses it
    assert sum(c.startswith("S2_GOOD") for c in calls) == 4  # metadata + 3 headers, once
    flaky = _Item("S2_FLAKY")
    first = pc.read_sources(flaky, None)
    assert isinstance(first["metadata"], TimeoutError) and "S2_FLAKY" not in pc._SOURCES
    second = pc.read_sources(flaky, None)  # the next lake that shares it reads it again
    assert second["metadata"] == MTD_0513 and "S2_FLAKY" in pc._SOURCES
    pc._SOURCES.clear()
