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
    monkeypatch.setattr(lr, "_spawn", lambda target: target())  # the refresh, inline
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


def test_a_request_never_waits_for_the_refresh(monkeypatch):
    started = []
    monkeypatch.setattr(lr, "_enabled", True)
    monkeypatch.setattr(lr, "_spawn", lambda target: started.append(target))  # not run yet
    lr._cache.clear()
    assert lr.latest(lambda p: {"version": "unreleased"}) is None  # served the fallback at once
    assert len(started) == 1
    assert (
        lr.latest(lambda p: {"version": "unreleased"}) is None and len(started) == 1
    )  # one at a time
    started[0]()  # the refresh lands
    assert lr.latest(lambda p: {"version": "unreleased"})["ledger"] == {"version": "unreleased"}


def test_a_failed_refresh_keeps_the_last_good_value_and_a_failed_start_frees_the_lock(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(lr, "_enabled", True)
    monkeypatch.setattr(lr, "_now", lambda: clock[0])
    monkeypatch.setattr(lr, "_spawn", lambda target: target())
    lr._cache.clear()
    good = {"version": "unreleased", "head": "h"}
    lr.latest(lambda p: good)
    assert lr.latest(lambda p: good)["ledger"] == good
    clock[0] = lr.CACHE_S + 1
    lr.latest(lambda p: (_ for _ in ()).throw(OSError("GitLab is slow")))
    assert lr.latest(lambda p: good)["ledger"] == good  # still the last good one

    def no_thread(target):
        raise RuntimeError("can't start new thread")

    clock[0] = 10 * lr.CACHE_S
    monkeypatch.setattr(lr, "_spawn", no_thread)
    lr.latest(lambda p: good)
    assert lr._lock.acquire(blocking=False)  # the lock was released
    lr._lock.release()
