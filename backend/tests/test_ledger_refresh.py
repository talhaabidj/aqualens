"""Reading the daily refresh job's ledger and sessions from GitLab."""

from __future__ import annotations

from app.services import ledger_refresh as lr


def test_only_an_unreleased_ledger_is_taken_and_errors_fall_back():
    ledger = {"version": "unreleased", "head": "h"}
    sessions = {"sessions": [{"entry": "e"}]}

    def get(path: str):
        assert "jobs/artifacts/main/raw/reports/ledger/" in path and path.endswith(
            "job=ledger-refresh"
        )
        return ledger if path.split("?")[0].endswith("unreleased.json") else sessions

    assert lr.read(get) == {"ledger": ledger, "sessions": sessions}
    assert lr.read(lambda p: {"version": "1.1.0"}) is None  # a release ledger is not this
    assert lr.read(lambda p: (_ for _ in ()).throw(OSError("down"))) is None

    def no_sessions(path: str):
        if path.split("?")[0].endswith("unreleased.json"):
            return ledger
        raise OSError("not there yet")

    assert lr.read(no_sessions) == {"ledger": ledger, "sessions": None}


def test_the_read_is_cached_and_retried_sooner_after_a_failure(monkeypatch):
    calls = []
    clock = [0.0]
    monkeypatch.setattr(lr, "_enabled", True)
    monkeypatch.setattr(lr, "_now", lambda: clock[0])
    lr._cache.clear()

    def get(path: str):
        calls.append(path)
        raise OSError("down")

    assert lr.latest(get) is None
    clock[0] = 200.0
    assert lr.latest(get) is None and len(calls) == 1  # within the 5-minute retry window
    clock[0] = 400.0
    lr.latest(get)
    assert len(calls) == 2
    monkeypatch.setattr(lr, "_enabled", False)
    assert lr.latest(get) is None and len(calls) == 2  # switched off: never reads
