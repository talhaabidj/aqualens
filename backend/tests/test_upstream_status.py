"""Today's Upstream Watch result on /verified: read from GitLab without a token, cached, never fatal."""

from __future__ import annotations

from typing import Any

from app.services import upstream_status as us

REPORT = {
    "checked_at": "2026-10-19T06:11:09+00:00",
    "healthy": False,
    "new_baselines": [],
    "fingerprint": "dfbaf40832ba",
    "sites": [
        {"site": "erie_west", "acquired": "2026-10-07T16:27:01Z", "processing_baseline": "05.13",
         "level": "low", "invariants": [{"name": "dark_water_nir_p10", "passed": True, "value": 0.01, "threshold": 0.03}]},
        {"site": "winam_gulf", "acquired": "2026-10-14T08:04:51Z", "processing_baseline": "05.13",
         "level": "medium", "invariants": [{"name": "dark_water_nir_p10", "passed": False, "value": 0.04, "threshold": 0.03}]},
        {"site": "atitlan", "acquired": None, "processing_baseline": None, "level": None,
         "skipped": "no scene with <20% cloud", "invariants": []},
    ],
}  # fmt: skip


def gitlab(report: dict[str, Any] | None = REPORT, issues: list[dict[str, Any]] | None = None):
    calls: list[str] = []

    def get(path: str) -> Any:
        calls.append(path)
        if "pipelines?source=schedule" in path:
            return [{"id": 11}, {"id": 10}]
        if path.endswith("pipelines/11/jobs"):
            return [{"name": "green-report", "id": 1, "web_url": "j1"}]  # no watch in this one
        if path.endswith("pipelines/10/jobs"):
            return [{"name": "upstream-watch", "id": 7, "web_url": "https://g/jobs/7"}]
        if "artifacts" in path:
            if report is None:
                raise OSError("gone")
            return report
        if "go-ahead-inbox" in path:
            return [{"web_url": "https://g/11"}]
        if "issues?" in path:
            return issues or []
        raise AssertionError(path)

    return get, calls


def test_the_newest_watch_is_read_with_its_evidence_issue():
    issue = {"iid": 9, "title": "Earth Truth: upstream", "web_url": "https://g/9",
             "description": "fingerprint: `dfbaf40832ba`"}  # fmt: skip
    get, calls = gitlab(
        issues=[{"iid": 3, "title": "x", "web_url": "u", "description": "other"}, issue]
    )
    live = us.read(get)
    assert live is not None
    assert live["checked_at"].startswith("2026-10-19") and live["healthy"] is False
    assert live["job_url"] == "https://g/jobs/7"  # the older pipeline that ran the watch
    assert live["issue"] == {"iid": 9, "title": "Earth Truth: upstream", "url": "https://g/9"}
    assert live["inbox_url"] == "https://g/11"
    winam = next(lake for lake in live["lakes"] if lake["site"] == "winam_gulf")
    assert winam["failing"] == [
        {"check": "dark_water_nir_p10", "value": 0.04, "limit": 0.03, "known": None}
    ]
    assert winam["acquired"] == "2026-10-14"
    assert next(lake for lake in live["lakes"] if lake["site"] == "atitlan")["skipped"]
    assert not any("private_token" in c.lower() for c in calls)


def test_an_unreadable_gitlab_gives_none_and_is_asked_again_sooner(monkeypatch):
    get, _ = gitlab(report=None)
    assert us.read(get) is None
    now = [100.0]
    monkeypatch.setattr(us, "_now", lambda: now[0])
    us._cache.clear()
    assert us.latest(get) is None
    good, _ = gitlab()
    now[0] += us.RETRY_S + 1
    assert us.latest(good) is not None
    now[0] += us.CACHE_S - 1
    assert us.latest(get) is not None  # still the cached good answer
    us._cache.clear()


def test_verified_live_serves_the_three_checks(client, monkeypatch):
    from app.api.v1.endpoints import health

    monkeypatch.setattr(us, "latest", lambda: us.summarise(REPORT, None, "https://g/jobs/7"))
    monkeypatch.setattr(health, "cached_models", lambda: {"status": "not_checked", "models": []})
    body = client.get("/api/v1/verified/live").json()
    assert body["upstream"]["lakes"][1]["failing"][0]["check"] == "dark_water_nir_p10"
    assert body["science"]["status"] in {"ok", "degraded", "too_few"}
    assert body["models"]["status"] == "not_checked"


def test_a_check_without_a_value_is_left_out_and_no_fingerprint_links_no_issue():
    report = {
        **REPORT,
        "fingerprint": "",
        "sites": [
            {"site": "x", "invariants": [{"name": "c", "passed": False, "value": None, "threshold": 0.03}]}
        ],
    }  # fmt: skip
    get, _ = gitlab(report, issues=[{"iid": 3, "title": "t", "web_url": "u", "description": "a-b"}])
    live = us.read(get)
    assert live is not None and live["lakes"][0]["failing"] == [] and live["issue"] is None


def test_a_caller_never_waits_for_another_callers_refresh(monkeypatch):
    us._cache.clear()
    us._cache["upstream"] = (0.0, {"stale": True})  # expired
    assert us._lock.acquire(blocking=False)
    try:
        assert us.latest(lambda path: 1 / 0) == {"stale": True}  # refresh in progress elsewhere
    finally:
        us._lock.release()
    us._cache.clear()


def test_a_recorded_known_condition_reaches_the_page_with_its_reason():
    report = {
        "healthy": True,
        "sites": [
            {
                "site": "winam_gulf",
                "invariants": [
                    {
                        "name": "dark_water_nir_p10",
                        "passed": False,
                        "value": 0.04,
                        "threshold": 0.03,
                        "known": "a dense bloom",
                    }
                ],
            }
        ],
    }
    [lake] = us.summarise(report, None, "https://g/jobs/7")["lakes"]
    assert lake["failing"][0]["known"] == "a dense bloom"


PROVIDER = {
    "checked": True,
    "healthy": False,
    "breaks": ["nodata_declared"],
    "unknown_breaks": ["nodata_declared"],
    "known": {},
    "affects_aqualens": False,
    "fingerprint": "abc123def456",
    "clauses": [
        {"name": "nodata_declared", "severity": "break", "expected": "GDAL_NODATA 0 on every band file",
         "detail": "tools that trust the file header see empty pixels as data", "passing": [],
         "failing": [{"site": "rawal", "scene": "S2B_R", "baseline": "05.13", "observed": "GDAL_NODATA: B04 none"}]},
        {"name": "nodata_pixels_unscored", "severity": "break", "expected": "0",
         "detail": "AquaLens masks DN 0 itself", "passing": ["rawal"], "failing": []},
    ],
}  # fmt: skip


def test_the_provider_contract_reaches_the_page_with_its_issue():
    report = {**REPORT, "provider": PROVIDER}
    filed = {"iid": 12, "title": "Data provider contract", "web_url": "https://g/12",
             "description": "provider fingerprint: `abc123def456`"}  # fmt: skip
    get, calls = gitlab(report=report, issues=[filed])
    live = us.read(get)
    assert live is not None
    prov = live["provider"]
    assert prov["checked"] and not prov["healthy"] and not prov["affects_aqualens"]
    nodata, unscored = prov["clauses"]
    assert nodata["passing"] == 0 and nodata["failing"][0]["observed"].endswith("B04 none")
    assert unscored["passing"] == 1 and unscored["failing"] == []
    assert prov["issue"] == {"iid": 12, "title": "Data provider contract", "url": "https://g/12"}
    assert any("labels=provider-contract" in c and "state=all" in c for c in calls)


def test_a_report_from_before_the_contract_has_no_provider_block():
    assert us.summarise(REPORT, None, "https://g/jobs/7")["provider"] is None


def test_a_known_provider_break_shows_its_reason():
    known = {**PROVIDER, "known": {"nodata_declared": {"reason": "reported upstream, waiting"}}}
    prov = us.summarise_provider(known, None)
    assert prov is not None and prov["clauses"][0]["known"] == "reported upstream, waiting"


def test_verified_live_serves_the_provider_contract(client, monkeypatch):
    from app.api.v1.endpoints import health

    report = {**REPORT, "provider": PROVIDER}
    monkeypatch.setattr(us, "latest", lambda: us.summarise(report, None, "https://g/jobs/7"))
    monkeypatch.setattr(health, "cached_models", lambda: {"status": "not_checked", "models": []})
    prov = client.get("/api/v1/verified/live").json()["upstream"]["provider"]
    assert prov["healthy"] is False and prov["affects_aqualens"] is False
    assert [c["name"] for c in prov["clauses"]] == ["nodata_declared", "nodata_pixels_unscored"]
    assert prov["clauses"][0]["failing"][0]["scene"] == "S2B_R"


def test_an_unread_provider_clause_reaches_the_page_as_unread():
    unread = {
        **PROVIDER,
        "clauses": [{**PROVIDER["clauses"][1], "passing": [], "unread": ["rawal"]}],
    }
    prov = us.summarise_provider(unread, None)
    assert (
        prov is not None
        and prov["clauses"][0]["passing"] == 0
        and prov["clauses"][0]["unread"] == 1
    )
