"""The lifecycle report on /verified/lifecycle: read from GitLab without a token, cached, never fatal."""

from __future__ import annotations

from typing import Any

from app.services import lifecycle_status as ls

DOC = {
    "generated_at": "2026-10-25T12:00:00Z",
    "main": {
        "sha": "abc",
        "status": "success",
        "url": None,
        "green_since": None,
        "failing_issue": None,
    },
    "production": {"deployed": False},
    "stages": [{"id": "plan", "result": "ok", "last_run_at": None, "facts": ["x"], "links": []}],
    "inbox": {"url": None, "updated_at": None, "items": []},
    "incidents": [],
    "pipelines_footprint": [],
}


def gitlab(doc: dict[str, Any] | None = DOC) -> tuple[Any, list[str]]:
    calls: list[str] = []

    def get(path: str) -> Any:
        calls.append(path)
        if "pipelines?ref=" in path:
            return [{"id": 11}, {"id": 10}]
        if path.endswith("pipelines/11/jobs?per_page=100"):
            return [{"name": "green-report", "id": 1, "status": "success", "web_url": "j1"}]
        if path.endswith("pipelines/10/jobs?per_page=100"):
            return [
                {
                    "name": "lifecycle-report",
                    "id": 7,
                    "status": "success",
                    "web_url": "https://g/jobs/7",
                }
            ]
        if "artifacts" in path:
            if doc is None:
                raise OSError("gone")
            return doc
        raise AssertionError(path)

    return get, calls


def test_the_newest_report_is_read_from_the_pipeline_that_has_the_job() -> None:
    get, calls = gitlab()
    doc = ls.read(get)
    assert doc is not None
    assert doc["generated_at"] == "2026-10-25T12:00:00Z" and doc["job_url"] == "https://g/jobs/7"
    assert calls[-1] == "projects/87574631/jobs/7/artifacts/reports/lifecycle/lifecycle.json"


def test_a_missing_or_wrong_artifact_gives_none() -> None:
    get, _ = gitlab(doc=None)
    assert ls.read(get) is None
    get, _ = gitlab(doc={"not": "a report"})
    assert ls.read(get) is None
    get, _ = gitlab(doc={"stages": [], "main": {}})  # some keys, not a whole report
    assert ls.read(get) is None

    def down(path: str) -> Any:
        raise OSError("down")

    assert ls.read(down) is None


def test_latest_is_cached_and_retried_sooner_after_a_failed_read(monkeypatch) -> None:
    clock = [0.0]
    monkeypatch.setattr(ls, "_now", lambda: clock[0])
    ls._cache.clear()
    get, calls = gitlab()
    assert ls.latest(get) is not None
    assert ls.latest(get) is not None
    assert len([c for c in calls if "artifacts" in c]) == 1  # the second call was a cache hit
    ls._cache.clear()
    bad, bad_calls = gitlab(doc=None)
    assert ls.latest(bad) is None
    clock[0] = ls.RETRY_S + 1
    assert ls.latest(bad) is None
    assert len([c for c in bad_calls if "artifacts" in c]) == 2  # retried after RETRY_S
    ls._cache.clear()
