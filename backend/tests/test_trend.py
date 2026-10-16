"""Monthly satellite trend: windows, robust slope, summary, gaps and caching (no network)."""

from __future__ import annotations

from datetime import date

import pytest

from app.services import trend
from app.services.trend import MonthLook


def test_month_windows_are_calendar_months_oldest_first_ending_today():
    windows = trend.month_windows(date(2026, 3, 14), 4)
    assert windows == [
        (date(2025, 12, 1), date(2025, 12, 31)),
        (date(2026, 1, 1), date(2026, 1, 31)),
        (date(2026, 2, 1), date(2026, 2, 28)),
        (date(2026, 3, 1), date(2026, 3, 14)),
    ]


def test_theil_sen_ignores_one_odd_month():
    points = [(0, 10.0), (1, 12.0), (2, 14.0), (3, 90.0), (4, 18.0)]
    assert trend.theil_sen(points) == pytest.approx(2.0)
    assert trend.theil_sen([(0, 1.0)]) is None


def _look(month: int, score: float, chla: float) -> MonthLook:
    return MonthLook(date(2026, month, 1), date(2026, month, 10), f"S2X_{month}", score,
                     "medium" if score >= 33 else "low", chla, "high")  # fmt: skip


def test_one_year_reports_persistence_and_peak_but_no_direction():
    """A bloom season inside one year is not a trend."""
    looks = [_look(1, 20, 8), None, _look(3, 30, 13), _look(4, 40, 15), _look(5, 50, 20)]
    s = trend.summarise(looks)
    assert s["months_seen"] == 4 and s["months"] == 5
    assert s["persistence"] == 0.75  # 3 of 4 seen months at or above 12 ug/L
    assert s["peak_month"] == "2026-05-01"
    assert s["direction"] is None and "two different years" in s["direction_note"]
    assert trend.summarise([None, None])["direction"] is None


def test_seasonal_slope_compares_the_same_month_across_years():
    def look(year, month, score):
        return MonthLook(
            date(year, month, 1), date(year, month, 9), "S2X", score, "low", 8.0, "high"
        )

    # A strong seasonal cycle, but each month 12 points higher than a year before.
    looks = [look(2025, m, 10 + 5 * m) for m in range(1, 13)] + [
        look(2026, m, 22 + 5 * m) for m in range(1, 13)
    ]
    s = trend.summarise(looks)
    assert s["slope_per_year"] == 12.0 and s["direction"] == "rising"
    flat = [look(2025, m, 10 + 5 * m) for m in range(1, 13)] + [
        look(2026, m, 10 + 5 * m) for m in range(1, 13)
    ]
    assert trend.summarise(flat)["direction"] == "stable"


def test_trend_caches_finished_months_and_the_current_month_for_an_hour(monkeypatch):
    calls = []

    def fake(geometry, first, last):
        calls.append(first)
        if first.month == 8:
            raise TimeoutError("unreachable")  # a gap, not a failure
        return _look(first.month, 25.0, 9.0) if first.month != 9 else None

    trend._CACHE.clear()
    trend._CURRENT.clear()
    out = trend.trend("wb-1", {}, months=3, today=date(2026, 10, 5), look=fake)
    assert [m["look"] is None for m in out["months"]] == [True, True, False]
    assert out["summary"]["months_seen"] == 1
    trend.trend("wb-1", {}, months=3, today=date(2026, 10, 5), look=fake)
    assert calls.count(date(2026, 9, 1)) == 1  # September (finished, no clear view) is cached
    assert calls.count(date(2026, 10, 1)) == 1  # the current month is kept for an hour
    assert calls.count(date(2026, 8, 1)) == 2  # an unreachable month is retried, not cached
    assert trend.uncached_months("wb-1", 3, today=date(2026, 10, 5)) == 1  # only August

    monkeypatch.setattr(trend, "CURRENT_MONTH_TTL_S", 0.0)  # the hour has passed
    trend.trend("wb-1", {}, months=3, today=date(2026, 10, 5), look=fake)
    assert calls.count(date(2026, 10, 1)) == 2  # the current month is read again


def test_trend_endpoint_404_and_shape(client, monkeypatch, sample_polygon):
    monkeypatch.setattr(trend, "month_look", lambda geometry, first, last: None)
    assert (
        client.get("/api/v1/water-bodies/00000000-0000-0000-0000-000000000000/trend").status_code
        == 404
    )
    wb = client.post(
        "/api/v1/water-bodies", json={"name": "Lake", "geometry": sample_polygon}
    ).json()
    body = client.get(f"/api/v1/water-bodies/{wb['id']}/trend?months=2").json()
    assert len(body["months"]) == 2 and body["summary"]["months_seen"] == 0


def test_offline_deployments_report_every_month_as_a_gap_without_network(monkeypatch):
    from app.core import config

    monkeypatch.setenv("AQUALENS_USE_SAMPLE_PROVIDER", "1")
    config.get_settings.cache_clear()
    monkeypatch.setattr(trend, "month_look", lambda *a: pytest.fail("no live reads offline"))
    try:
        out = trend.trend("offline", {}, months=3, today=date(2026, 10, 5))
    finally:
        config.get_settings.cache_clear()
    assert out["summary"]["months_seen"] == 0 and all(m["look"] is None for m in out["months"])


def test_concurrent_requests_for_the_same_month_read_it_once():
    import threading
    import time

    calls = []
    started = threading.Event()

    def slow(geometry, first, last):
        calls.append(first)
        started.set()
        time.sleep(0.2)
        return None

    trend._CACHE.clear()
    trend._CURRENT.clear()
    worker = threading.Thread(
        target=trend.trend,
        args=("wb-dup", {}, 1),
        kwargs={"today": date(2026, 10, 5), "look": slow},
    )
    worker.start()
    started.wait(2)
    trend.trend("wb-dup", {}, 1, today=date(2026, 10, 5), look=slow)
    worker.join()
    assert calls == [date(2026, 10, 1)]  # the second request waited for the first read


def test_a_transient_gap_marks_the_view_incomplete_and_uncacheable(
    client, monkeypatch, sample_polygon
):
    from app.core import config

    def flaky(geometry, first, last):
        raise TimeoutError("Planetary Computer did not answer")

    monkeypatch.setenv("AQUALENS_USE_SAMPLE_PROVIDER", "0")  # a live deployment
    config.get_settings.cache_clear()
    monkeypatch.setattr(trend, "month_look", flaky)
    trend._CACHE.clear()
    trend._CURRENT.clear()
    wb = client.post(
        "/api/v1/water-bodies", json={"name": "Lake", "geometry": sample_polygon}
    ).json()
    response = client.get(f"/api/v1/water-bodies/{wb['id']}/trend?months=2")
    assert response.json()["complete"] is False
    assert response.headers["cache-control"] == "no-store"
    monkeypatch.setattr(trend, "month_look", lambda geometry, first, last: None)
    response = client.get(f"/api/v1/water-bodies/{wb['id']}/trend?months=2")
    config.get_settings.cache_clear()
    assert response.json()["complete"] is True
    assert response.headers["cache-control"] == "public, max-age=3600"
