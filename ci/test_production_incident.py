"""Tests for ci/production_incident.py: one incident issue per outage, a note on recovery."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import production_incident as pi

ENV = {"CI_PROJECT_ID": "1", "CI_JOB_URL": "https://g/jobs/7"}


class Fake:
    def __init__(self, open_issues):
        self.open = open_issues
        self.calls = []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return self.open
        return {"iid": 12}


def record(tmp_path, **over):
    rec = {
        "api_health_s": 0.2,
        "web_status": 200,
        "web_s": 0.4,
        "build": "1.1.0",
        "revision": "abc",
        "science_version": "1.1.0",
        "earth_truth": "pass",
        "new_violations": 0,
        "science_health": {
            "window_days": 7,
            "status": "degraded",
            "recent": {"n": 12, "insufficient_share": 0.6},
        },
        **over,
    }
    (tmp_path / "health.json").write_text(json.dumps(rec))


def test_a_first_failure_opens_one_issue_with_the_evidence(tmp_path):
    record(tmp_path)
    fake = Fake([])
    assert pi.main(["1", str(tmp_path)], call=fake, env=ENV) == 1
    method, path, body = fake.calls[-1]
    assert (method, path) == ("POST", "/projects/1/issues")
    assert body["labels"] == "production-incident"
    assert "nothing has been changed" in body["description"]
    assert "| Science health (last 7 days) | degraded: 12 assessments" in body["description"]
    assert "https://g/jobs/7" in body["description"]


def test_later_failures_add_to_the_open_issue(tmp_path):
    (tmp_path / "health.json").write_text(json.dumps({"up": False, "exit_code": 7}))
    fake = Fake([{"iid": 5}])
    assert pi.main(["7", str(tmp_path)], call=fake, env=ENV) == 7
    method, path, body = fake.calls[-1]
    assert (method, path) == ("POST", "/projects/1/issues/5/notes")
    assert "exit code 7: the API or the web app did not answer" in body["body"]


def test_recovery_is_noted_once_and_a_person_closes_the_issue(tmp_path):
    record(tmp_path, science_health={"window_days": 7, "status": "ok", "recent": {"n": 3}})
    fake = Fake([{"iid": 5, "labels": ["production-incident"]}])
    assert pi.main(["0", str(tmp_path)], call=fake, env=ENV) == 0
    (m1, p1, b1), (m2, p2, b2) = fake.calls[1:]
    assert (m1, p1) == ("POST", "/projects/1/issues/5/notes")
    assert b1["body"].startswith("Production answers again.")
    assert (m2, p2, b2) == ("PUT", "/projects/1/issues/5", {"add_labels": "production-recovered"})
    assert not any("state_event" in (b or {}) for _, _, b in fake.calls)  # never closed here
    quiet = Fake([{"iid": 5, "labels": ["production-incident", "production-recovered"]}])
    assert pi.main(["0", str(tmp_path)], call=quiet, env=ENV) == 0
    assert [m for m, _, _ in quiet.calls] == ["GET"]  # the next healthy day adds nothing


def test_a_failure_after_a_recovery_says_so_and_clears_the_marker(tmp_path):
    record(tmp_path)
    fake = Fake([{"iid": 5, "labels": ["production-incident", "production-recovered"]}])
    assert pi.main(["1", str(tmp_path)], call=fake, env=ENV) == 1
    (m1, p1, b1), (m2, p2, b2) = fake.calls[1:]
    assert (m1, p1, b1) == (
        "PUT",
        "/projects/1/issues/5",
        {"remove_labels": "production-recovered"},
    )
    assert (m2, p2) == ("POST", "/projects/1/issues/5/notes")
    assert b2["body"].startswith("Failing again.")


def test_healthy_with_no_incident_does_nothing_and_errors_never_mask_the_result(tmp_path):
    fake = Fake([])
    assert pi.main(["0", str(tmp_path)], call=fake, env=ENV) == 0
    assert [m for m, _, _ in fake.calls] == ["GET"]

    def broken(*args):
        raise OSError("GitLab down")

    assert pi.main(["1", str(tmp_path)], call=broken, env=ENV) == 1
