"""Memory: trend reads are bounded across requests, and the footprint uses the deployed size."""

from __future__ import annotations

import re
import threading
import time
from datetime import date
from pathlib import Path

from app.green.footprint import API_MEMORY_GB
from app.services import trend

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "gcp" / "deploy.sh"


def test_the_footprint_uses_the_memory_the_api_is_deployed_with():
    match = re.search(r"aqualens-api .*?--memory (\d+)Gi", DEPLOY.read_text(), re.S)
    assert match, "deploy.sh no longer sets the API's memory"
    assert float(match.group(1)) == API_MEMORY_GB


def test_live_month_reads_are_bounded_across_trend_requests():
    running, peak, lock = 0, 0, threading.Lock()

    def slow_look(_geometry, first: date, _last: date):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return None

    threads = [
        threading.Thread(target=trend.trend, args=(f"lake-{i}", {}, 6), kwargs={"look": slow_look})
        for i in range(3)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak == trend.MONTH_READS  # three visitors, twelve workers, two reads at a time


def test_release_memory_is_safe_anywhere():
    trend.release_memory()  # glibc or not, it never raises


def test_memory_is_released_only_after_a_live_read(monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(trend, "release_memory", lambda: calls.append(1))

    def look(_geometry, _first, _last):
        return None

    monkeypatch.setattr(trend, "month_look", look)
    trend.trend("memory-lake", {}, 3, today=date(2026, 6, 15), look=look)
    assert calls == [1]  # three months read live
    trend.trend("memory-lake", {}, 3, today=date(2026, 6, 15), look=look)
    assert calls == [1]  # all three from the caches: no GC pass
