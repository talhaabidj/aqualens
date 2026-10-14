"""The demo seed: monthly windows, idempotency, and removal of runs without a usable scene."""

from __future__ import annotations

from datetime import date

from app import demo


def test_month_windows_clip_to_today_and_skip_the_future():
    today = date(2026, 10, 14)
    assert demo.month_windows(["2026-09", "2026-10", "2026-11"], today) == [
        (date(2026, 9, 1), date(2026, 9, 30)),
        (date(2026, 10, 1), date(2026, 10, 14)),
    ]
    assert demo.default_months(today) == ["2026-07", "2026-08", "2026-09", "2026-10"]
    assert demo.default_months(date(2026, 2, 3), 3) == ["2025-12", "2026-01", "2026-02"]


def test_seed_skips_done_windows_and_removes_failed_runs(monkeypatch):
    calls: list[tuple[str, str]] = []
    statuses = iter(["failed", "complete"])  # first try fails, the retry with more cloud succeeds

    def fake(api, method, path, body=None):
        calls.append((method, path))
        if path.startswith("/api/v1/water-bodies?"):
            return [{"id": "wb1", "name": "Rawal Lake", "drinking_water_source": True}]
        if path.startswith("/api/v1/sessions?water_body_id="):
            return [{"start_date": "2026-09-01", "end_date": "2026-09-30", "status": "complete"}]
        if method == "POST" and path == "/api/v1/sessions":
            return {"id": f"s{len(calls)}", "status": "pending", "cloud": body["max_cloud_cover"]}
        if method == "GET" and path.startswith("/api/v1/sessions/"):
            return {"id": path.rsplit("/", 1)[1], "status": next(statuses),
                    "scene_capture_date": "2026-08-20T10:00:00", "risk": {"score": 0.3, "level": "low"}}  # fmt: skip
        if method == "DELETE":
            return None
        raise AssertionError((method, path))

    monkeypatch.setattr(demo, "_request", fake)
    monkeypatch.setattr(demo.time, "sleep", lambda _s: None)
    code = demo.main(
        ["--api", "http://x", "--lakes", "Rawal Lake", "--windows", "2026-08", "2026-09"]
    )
    assert code == 0
    posts = [c for c in calls if c == ("POST", "/api/v1/sessions")]
    deletes = [c for c in calls if c[0] == "DELETE"]
    assert len(posts) == 2 and len(deletes) == 1  # August: one failed try removed, one success
    # September already had a completed assessment, so it was not run again; the lake was reused.
    assert ("POST", "/api/v1/water-bodies") not in calls


def test_changes_carry_the_operator_key_and_reads_do_not(monkeypatch):
    seen: list[tuple[str, str | None]] = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b"{}"

    def fake_urlopen(req, timeout):
        seen.append((req.get_method(), req.get_header("Authorization")))
        return Resp()

    monkeypatch.setenv("AQUALENS_ADMIN_TOKEN", "k3y")
    monkeypatch.setattr(demo.urllib.request, "urlopen", fake_urlopen)
    demo._request("http://x", "GET", "/api/v1/water-bodies")
    demo._request("http://x", "PATCH", "/api/v1/water-bodies/1", {"drinking_water_source": True})
    assert seen == [("GET", None), ("PATCH", "Bearer k3y")]
