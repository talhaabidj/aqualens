from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approval_ledger as al  # noqa: E402
import decision_brief as db  # noqa: E402
import gitlab_rate as gr  # noqa: E402


def test_a_429_waits_as_long_as_gitlab_asks():
    assert gr.retry_after({"Retry-After": "60"}, 1) == 60
    assert gr.retry_after({"RateLimit-Reset": "1030"}, 1, now=1000) == 30
    assert gr.retry_after({}, 3) == 8  # no header: back off
    assert gr.retry_after({"Retry-After": "soon"}, 2) == 4
    assert gr.retry_after({"Retry-After": "3600"}, 1) == gr.MAX_WAIT


def test_a_reader_pauses_when_few_requests_are_left():
    waits: list[float] = []
    gr.pace({"RateLimit-Remaining": "500", "RateLimit-Reset": "1040"}, waits.append, now=1000)
    gr.pace({"RateLimit-Remaining": "3", "RateLimit-Reset": "1040"}, waits.append, now=1000)
    gr.pace({"RateLimit-Remaining": "3", "RateLimit-Reset": "990"}, waits.append, now=1000)
    gr.pace({}, waits.append, now=1000)
    assert waits == [40]


class _Answer:
    def __init__(self, body: Any, headers: dict[str, str] | None = None):
        self.body, self.headers = json.dumps(body).encode(), headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, *args):
        return self.body


def _limited(retry: str = "30") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://g/api/v4/x", 429, "Too Many Requests", {"Retry-After": retry}, io.BytesIO()
    )


def _serve(monkeypatch, answers: list[Any]) -> None:
    def urlopen(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)


def test_the_ledger_reader_outlasts_a_rate_limit(monkeypatch):
    # More 429s than ordinary retries, each after GitLab's wait: the ledger still reads.
    answers: list[Any] = [_limited()] * 5 + [_Answer({"ok": 1})]
    _serve(monkeypatch, answers)
    waits: list[float] = []
    assert al.token_get("https://g/api/v4", "t", sleep=waits.append)("projects/1") == {"ok": 1}
    assert waits == [30] * 5

    answers[:] = [_limited()] * gr.RATE_LIMITED_ATTEMPTS
    with pytest.raises(al.LedgerError):
        al.token_get("https://g/api/v4", "t", sleep=waits.append)("projects/1")


def test_the_inbox_waits_on_a_rate_limit_and_paces_itself(monkeypatch):
    low = {"RateLimit-Remaining": "1", "RateLimit-Reset": "9999999999"}
    answers: list[Any] = [_limited("12"), _Answer({"iid": 11}, low)]
    _serve(monkeypatch, answers)
    waits: list[float] = []
    api = db.token_api("https://g/api/v4", "t", sleep=waits.append)
    assert api("PUT", "projects/1/issues/11", {"description": "x"}) == {"iid": 11}
    assert waits == [12, gr.MAX_WAIT]

    answers[:] = [urllib.error.HTTPError("https://g/api/v4/x", 500, "error", {}, None)]
    with pytest.raises(urllib.error.HTTPError):
        api("POST", "projects/1/issues", {"title": "x"})  # not safe to repeat
    answers[:] = [_limited()] * gr.RATE_LIMITED_ATTEMPTS
    with pytest.raises(urllib.error.HTTPError):
        api("GET", "projects/1")


def test_the_inbox_retries_a_timeout_or_5xx_only_where_repeating_is_safe(monkeypatch):
    answers: list[Any] = [TimeoutError("slow"), urllib.error.HTTPError("u", 502, "bad", {}, None),
                          _Answer({"ok": 1})]  # fmt: skip
    _serve(monkeypatch, answers)
    waits: list[float] = []
    api = db.token_api("https://g/api/v4", "t", sleep=waits.append)
    assert api("GET", "projects/1") == {"ok": 1} and waits == [2.0, 4.0]
    answers[:] = [TimeoutError("slow")] * db.TRANSIENT_ATTEMPTS
    with pytest.raises(TimeoutError):
        api("PUT", "projects/1/issues/11", {"description": "x"})
    # A POST may have been applied before the connection dropped: never sent twice.
    answers[:] = [TimeoutError("slow"), _Answer({"id": 2})]
    with pytest.raises(TimeoutError):
        api("POST", "projects/1/issues/11/notes", {"body": "x"})
    answers[:] = [urllib.error.HTTPError("u", 502, "bad", {}, None)]
    with pytest.raises(urllib.error.HTTPError):
        api("POST", "projects/1/issues", {"title": "x"})
