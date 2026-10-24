"""Tests for ci/agent_notes.py: every number an agent wrote, traced to a record no model wrote."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_notes as an

PROJECT = "87574631"
OWNER = {"id": 1, "username": "talhaabidj1"}
CI_BOT = {"id": 5, "username": "project_40568541_bot"}
ANALYST = {"id": 90, "username": "ai-aqualens-upstream-analyst-gitlab-ai-hackathon"}
TRIAGE = {"id": 91, "username": "ai-aqualens-science-triage-gitlab-ai-hackathon"}
JOB_URL = "https://gitlab.com/g/aqualens/-/jobs/4242"


class Fake:
    """A GitLab that answers from a dict of paths; list endpoints ignore paging parameters."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def __call__(self, path: str) -> Any:
        key = path.split("?", 1)[0]
        if key not in self.data:
            raise an.LedgerError(f"GitLab answered 404 for {path}")
        return self.data[key]


def _note(nid: int, author: dict[str, Any], body: str, at: str, system: bool = False) -> dict:
    return {"id": nid, "author": author, "body": body, "created_at": at, "system": system}


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buf.getvalue()


# ------------------------------------------------------------------------------- numbers


def test_references_dates_hashes_and_numbering_are_not_numbers():
    note = (
        "See https://gitlab.com/x/-/jobs/17439010036/artifacts/file/r.json and #16, !177, MR 160, "
        "job 17439010036, session 10004334 on 2026-10-24T16:42:20Z at 16:42. Scene "
        "S2B_MSIL2A_20261021T054849_R048_T43SCT_20261021T075258, hash 7df55bf277c0, band B08, v1.1.0.\n"
        "1. First item\n**2.** Second\n| 3 | a row |\nSoften statement 7 and step 2."
    )
    assert an.figures(note) == []


def test_figures_parse_signs_percentages_commas_and_precision():
    found = {
        f.text: f
        for f in an.figures("56 % of lakes; 0.1000 above; 1,234 rows; \u22120.05 drift; +3 points")
    }
    assert found["56 %"].value == 56 and found["56 %"].percent and found["56 %"].decimals == 0
    assert found["0.1000"].value == pytest.approx(0.1) and found["0.1000"].decimals == 4
    assert found["1,234"].value == 1234
    assert found["\u22120.05"].value == pytest.approx(-0.05)
    assert found["+3"].value == 3
    assert all(len(f.context) <= 90 for f in found.values())


def test_numbers_that_end_a_sentence_or_sit_in_a_list_are_still_numbers():
    found = an.figures("There were 77. The share was 56 %. Lakes 3, 4 and 5. Not 1.2.3 here.")
    assert [(f.text, f.value, f.percent) for f in found] == [
        ("77", 77.0, False),
        ("56 %", 56.0, True),
        ("3", 3.0, False),
        ("4", 4.0, False),
        ("5", 5.0, False),
    ]
    # Records can end a sentence with a figure too, and still back it.
    values = an.source_values(["In total 77.", "share 0.56."])
    fig, pct = an.figures("were 77. Share 56 %.")
    assert an.match(fig, values).backed and an.match(pct, values).backed


def test_match_uses_the_notes_precision_the_fraction_of_a_percentage_and_array_lengths():
    values = an.source_values(
        ['{"points": [1, 2, 5], "share": 0.56, "diff": 0.1000}', "the 70 lakes"]
    )
    (fig,) = an.figures("rose 0.1")
    assert an.match(fig, values).backed and fig.by == "0.1000"
    (pct,) = an.figures("56 % of them")
    assert an.match(pct, values).backed and "fraction" in pct.by
    (count,) = an.figures("3 points")
    assert an.match(count, values).backed and count.by == "an array of 3"
    (seven,) = an.figures("7 scenes")
    assert not an.match(seven, values).backed


# ------------------------------------------------------------------------------- the check


def _issue(description: str) -> dict[str, Any]:
    return {
        "iid": 16,
        "title": "Outside check: +0.100 on baseline 05.13",
        "description": description,
    }


def test_check_issue_backs_numbers_only_from_records_written_before_the_note_by_non_agents():
    issue = _issue(f"Finding: present. 1 of 2 scenes differ. Report: {JOB_URL}")
    notes = [
        _note(1, OWNER, "set status to **To do**", "2026-10-24T10:00:00Z", system=True),
        _note(2, CI_BOT, "Checked 9 readings per scene.", "2026-10-24T10:01:00Z"),
        _note(
            3,
            ANALYST,
            "On all 9 readings: 0.1227 against 0.0227; 1 of 2 scenes; 1543 pixels; see 42 cases.",
            "2026-10-24T10:05:00Z",
        ),
        _note(4, OWNER, "There were 77 such cases.", "2026-10-24T11:00:00Z"),
        _note(5, TRIAGE, "The analyst found 42 cases and 77 more.", "2026-10-24T12:00:00Z"),
    ]
    get = Fake({f"projects/{PROJECT}/issues/16/notes": notes})
    report = json.dumps({"bands": {"B08": {"theirs": 0.1227, "ours": 0.0227}}}).encode()

    def raw_get(path: str) -> bytes:
        if path == f"projects/{PROJECT}/jobs/4242/trace":
            return b"\x1b[32mrunning\x1b[0m 1543 pixels read\n"
        assert path == f"projects/{PROJECT}/jobs/4242/artifacts"
        return _zip({"reports/outside-check/report.json": report, "eco/run.bin": b"\x00\x01"})

    analyst, triage = an.check_issue(get, raw_get, PROJECT, issue, web="https://gitlab.example/aq")
    assert analyst.author == ANALYST["username"] and analyst.jobs == [4242]
    assert analyst.url == "https://gitlab.example/aq/-/issues/16#note_3"
    by_text = {f.text: f.backed for f in analyst.figures}
    # 9 from the CI note, 0.1227 and 0.0227 from the job's report, 1543 from its log (colour codes
    # stripped), 1 and 2 from the description.
    assert by_text == {
        "9": True,
        "0.1227": True,
        "0.0227": True,
        "1": True,
        "2": True,
        "1543": True,
        "42": False,
    }
    assert analyst.cited == 7 and analyst.backed == 6
    # The second agent's 42 is backed by nothing: a model's note never backs another's. The 77 is
    # backed by the owner's note, written before it.
    assert {f.text: f.backed for f in triage.figures} == {"42": False, "77": True}


def test_artifact_texts_ignores_missing_or_unreadable_archives_and_binary_files():
    def missing(path: str) -> bytes:
        raise an.LedgerError("404")

    assert an.artifact_texts(missing, PROJECT, 1) == {}
    assert an.artifact_texts(lambda p: b"not a zip", PROJECT, 1) == {}
    texts = an.artifact_texts(
        lambda p: _zip({"a/summary.md": b"# hi", "a/x.png": b"\x89PNG"}), PROJECT, 1
    )
    assert texts == {"a/summary.md": "# hi"}


def test_a_timed_out_download_is_retried_then_treated_as_unread(monkeypatch):
    calls: list[str] = []
    waits: list[float] = []

    def urlopen(request, timeout):
        calls.append(request.full_url)
        raise TimeoutError("The read operation timed out")

    monkeypatch.setattr(an.urllib.request, "urlopen", urlopen)
    raw_get = an.raw_get_with("token", "https://gitlab.example/api/v4", sleep=waits.append)
    with pytest.raises(an.LedgerError, match="could not be read"):
        raw_get("projects/1/jobs/2/artifacts")
    assert len(calls) == an.ATTEMPTS and waits == [2.0, 4.0]
    # The helpers turn that into an empty source, so one slow artifact never ends the run.
    assert an.artifact_texts(raw_get, "1", 2) == {}
    assert an.job_trace(raw_get, "1", 2) == ""

    def raw_timeout(path: str) -> bytes:
        raise TimeoutError("socket")

    assert an.artifact_texts(raw_timeout, "1", 2) == {}


def test_a_rate_limited_read_waits_as_asked_and_is_retried(monkeypatch):
    import email.message
    import urllib.error

    answers = iter([429, 429, None])
    waits: list[float] = []

    def urlopen(request, timeout):
        code = next(answers)
        if code is None:
            return io.BytesIO(b"PK")
        headers = email.message.Message()
        headers["Retry-After"] = "7"
        raise urllib.error.HTTPError(request.full_url, code, "Too Many Requests", headers, None)

    monkeypatch.setattr(an.urllib.request, "urlopen", urlopen)
    raw_get = an.raw_get_with("token", "https://gitlab.example/api/v4", sleep=waits.append)
    assert raw_get("projects/1/jobs/2/artifacts") == b"PK"
    # Retry-After is honoured before the back-off of each later attempt.
    assert waits == [7.0, 2.0, 7.0, 4.0]

    # A long Retry-After is capped at a minute, and there is no wait after the final attempt.
    def always_limited(request, timeout):
        headers = email.message.Message()
        headers["Retry-After"] = "600"
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", headers, None)

    monkeypatch.setattr(an.urllib.request, "urlopen", always_limited)
    waits.clear()
    with pytest.raises(an.LedgerError, match="could not be read"):
        raw_get("projects/1/jobs/3/trace")
    assert waits == [60.0, 2.0, 60.0, 4.0]


def test_run_filters_issues_and_write_reports_states_totals(tmp_path):
    issues = [
        {"iid": 1, "title": "one", "description": "10 lakes"},
        {"iid": 2, "title": "two", "description": "nothing here"},
    ]
    get = Fake(
        {
            f"projects/{PROJECT}/issues": issues,
            f"projects/{PROJECT}/issues/1/notes": [
                _note(1, ANALYST, "10 lakes and 11 rivers", "2026-10-24T10:00:00Z")
            ],
            f"projects/{PROJECT}/issues/2/notes": [
                _note(2, ANALYST, "no numbers", "2026-10-24T10:00:00Z")
            ],
        }
    )
    reports = an.run(get, lambda p: b"", PROJECT, [1])
    assert [r.issue for r in reports] == [1]
    reports = an.run(get, lambda p: b"", PROJECT)
    assert [r.issue for r in reports] == [1, 2]
    an.write_reports(reports, tmp_path)
    doc = json.loads((tmp_path / "report.json").read_text())
    assert doc["totals"] == {
        "notes": 2,
        "issues": 2,
        "cited": 2,
        "backed": 1,
        "unbacked": 1,
        "backed_share": 0.5,
        "in_code": 0,
        "by_agent": {ANALYST["username"]: {"notes": 2, "cited": 2, "backed": 1, "in_code": 0}},
    }
    text = (tmp_path / "summary.md").read_text()
    assert "state **2 numbers; 1 are found" in text
    assert "| #1 | upstream-analyst | [5 words]" in text
    assert "| #1 | upstream-analyst | `11` |" in text
    assert (
        tmp_path / "metrics.txt"
    ).read_text() == "agent_notes_numbers 2\nagent_notes_backed 1\nagent_notes_unbacked 1\n"


def test_markdown_without_unbacked_numbers_says_none():
    report = an.NoteReport(
        3,
        9,
        ANALYST["username"],
        "t",
        2,
        "u",
        [],
        [],
        [],
        0,
        [an.Figure("5", 5.0, False, 0, "c", True, "5")],
    )
    assert "## Unbacked numbers (0)\n\nNone." in an.markdown([report])
