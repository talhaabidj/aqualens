from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import security_watch as sw  # noqa: E402

URL = "https://gitlab.com/p/-/security/vulnerabilities/"


def node(i: int, kind: str = "DEPENDENCY_SCANNING", sev: str = "HIGH", **over: Any) -> dict:
    loc: dict[str, Any] = {
        "DEPENDENCY_SCANNING": {
            "file": "frontend/package-lock.json",
            "dependency": {"package": {"name": "next"}, "version": "15.5.18"},
        },
        "CONTAINER_SCANNING": {
            "image": "registry.gitlab.com/g/p/api:6939b2c0d090dfb8dff96b47bcf89498a3455790",
            "dependency": {"package": {"name": "libxml2"}, "version": "2.9.14"},
        },
        "SAST": {"file": "frontend/public/sw.js", "startLine": "74"},
        "SECRET_DETECTION": {"file": ".env.example", "startLine": "6"},
    }[kind]
    base = {
        "id": f"gid://gitlab/Vulnerability/{i}",
        "title": f"finding {i}",
        "severity": sev,
        "reportType": kind,
        "webUrl": f"{URL}{i}",
        "resolvedOnDefaultBranch": False,
        "solution": "Upgrade to 15.5.19 or above.",
        "location": loc,
    }
    return {**base, **over}


def test_each_scanner_names_its_source_and_what_was_found():
    dep = sw.finding(node(1))
    assert (dep.source, dep.what, dep.scanner, dep.fix_known) == (
        "frontend/package-lock.json",
        "next@15.5.18",
        "dependency",
        True,
    )
    image = sw.finding(node(2, "CONTAINER_SCANNING", "CRITICAL", solution=""))
    assert (image.source, image.what, image.severity, image.fix_known) == (
        "api:6939b2c0d090",
        "libxml2@2.9.14",
        "Critical",
        False,
    )
    sast = sw.finding(node(3, "SAST", solution=None))
    secret = sw.finding(node(4, "SECRET_DETECTION", "CRITICAL"))
    assert (sast.source, sast.what) == ("source files", "frontend/public/sw.js:74")
    assert (secret.source, secret.scanner) == ("source files", "secret detection")
    # GitLab's wording for "no fix yet" is not a fix.
    nofix = sw.finding(node(5, solution="Unfortunately, there is no solution available yet."))
    assert not nofix.fix_known
    assert sw.finding(node(6, resolvedOnDefaultBranch=True)) is None


def test_sources_with_the_most_critical_findings_come_first():
    found = [
        sw.finding(n)
        for n in (
            node(1),
            node(2, "CONTAINER_SCANNING", "CRITICAL"),
            node(3, "CONTAINER_SCANNING"),
            node(4, "SAST"),
            node(5, sev="CRITICAL"),
            node(6, sev="CRITICAL"),
        )
    ]
    groups = sw.group(found)
    assert [(g.name, g.counts["Critical"], g.counts["High"]) for g in groups] == [
        ("frontend/package-lock.json", 2, 1),
        ("api:6939b2c0d090", 1, 1),
        ("source files", 0, 1),
    ]
    assert groups[0].findings[0].severity == "Critical"


def test_the_description_records_what_it_reported_and_caps_each_source():
    found = [sw.finding(node(i)) for i in range(1, 16)]
    text = sw.body(found, "13c5547912345", "2026-10-19T14:08+00:00")
    assert "**0 Critical and 15 High findings are open**" in text
    assert "`13c55479`" in text and "and 3 more in the report" in text
    assert sw.reported_ids(text) == set(range(1, 16))
    assert f"Fingerprint: `{sw.fingerprint(found)}`" in text
    assert sw.fingerprint(reversed(found)) == sw.fingerprint(found)
    assert "@ai-aqualens-science-fix-proposal-gitlab-ai-hackathon" in text
    # A title with a pipe cannot break the table.
    piped = sw.finding(node(1, title="a | b"))
    assert "a \\| b" in sw.body([piped], "c" * 40, "t")


def test_one_issue_is_created_then_kept_up_to_date_without_repeating_itself():
    a, b, c = (sw.finding(node(i)) for i in (1, 2, 3))
    assert sw.plan([], None).action == "none"
    assert sw.plan([a, b], None).action == "create"
    issue = {"description": sw.body([a, b], "c" * 40, "t")}
    assert sw.plan([b, a], issue).action == "none"  # same findings: nothing posted
    fewer = sw.plan([a], issue)
    assert (fewer.action, fewer.note) == ("update", None)  # one fixed: description only
    more = sw.plan([a, b, c], issue)
    assert more.action == "update" and "finding 3" in more.note and "finding 1" not in more.note
    gone = sw.plan([], issue)
    assert gone.action == "update" and "No Critical or High finding" in gone.note


class FakeProject:
    def __init__(self, issues: list[dict]):
        self.p, self.issues, self.calls = "projects/1", issues, []

    def pages(self, path: str) -> list[dict]:
        assert "labels=security" in path
        return self.issues

    def api(self, method: str, path: str, body: dict | None = None) -> Any:
        self.calls.append((method, path, body))
        return {"iid": 13, "web_url": "https://gitlab.com/p/-/work_items/13"}


def test_filing_starts_security_triage_and_updates_never_restart_it():
    found = [sw.finding(node(1, sev="CRITICAL"))]
    started: list[int] = []
    project = FakeProject([{"iid": 7, "description": "a person's own security issue"}])
    url = sw.run(project, found, "c" * 40, "t", False, lambda iid: started.append(iid) or "s")
    assert url.endswith("/13") and started == [13]
    method, path, payload = project.calls[0]
    assert (method, path, payload["labels"]) == ("POST", "projects/1/issues", "security")

    watched = {"iid": 13, "web_url": "u", "description": sw.body(found, "c" * 40, "t")}
    project = FakeProject([watched])
    more = [*found, sw.finding(node(2))]
    sw.run(project, more, "c" * 40, "t", False, lambda iid: started.append(iid) or "s")
    assert started == [13]  # not started again
    assert [m for m, _, _ in project.calls] == ["PUT", "POST"]

    project = FakeProject([watched])
    assert sw.run(project, found, "c" * 40, "t", False, lambda iid: "s").startswith("nothing")
    assert project.calls == []
    assert sw.run(FakeProject([]), found, "c" * 40, "t", True, lambda iid: "s") == "would create"


def test_the_triage_consumer_is_found_by_its_catalog_name():
    nodes = [
        {
            "id": "gid://gitlab/Ai::Catalog::ItemConsumer/5",
            "item": {"name": "AquaLens · Science Triage"},
        },
        {"id": "gid://gitlab/Ai::Catalog::ItemConsumer/9", "item": {"name": sw.TRIAGE}},
    ]
    assert sw.triage_consumer(nodes) == 9 and sw.triage_consumer(nodes[:1]) is None


DECISIONS = """
[[decision]]
ids = [4, 5]
kind = "used in tests"
reason = "Placeholder for the local database."
decided = "#13"
"""


def test_a_decision_needs_ids_a_known_kind_a_reason_and_where_it_was_made():
    d = sw.load_decisions(DECISIONS)
    assert set(d) == {4, 5} and d[4].kind == "used in tests" and d[5].decided == "#13"
    assert sw.load_decisions("") == {}
    import pytest

    for bad in (
        DECISIONS.replace('kind = "used in tests"', 'kind = "fine"'),
        DECISIONS.replace('reason = "Placeholder for the local database."', 'reason = ""'),
        DECISIONS.replace('decided = "#13"', ""),
        DECISIONS.replace("ids = [4, 5]", "ids = []"),
        DECISIONS.replace("ids = [4, 5]", 'ids = "407414790"'),
        DECISIONS.replace("ids = [4, 5]", "ids = 5"),
        DECISIONS.replace("ids = [4, 5]", 'ids = [4, "5"]'),
        DECISIONS.replace("ids = [4, 5]", "ids = [true]"),
    ):
        with pytest.raises(ValueError):
            sw.load_decisions(bad)
    # The shipped file holds only reviewed entries (or none).
    sw.load_decisions(sw.DECISIONS.read_text())


def test_decided_findings_leave_the_open_list_and_are_shown_with_their_reason():
    found = [sw.finding(node(i, "SECRET_DETECTION", "CRITICAL")) for i in (4, 5)]
    found.append(sw.finding(node(6, sev="CRITICAL")))
    decisions = sw.load_decisions(DECISIONS)
    watched = {"iid": 13, "web_url": "u", "description": sw.body(found, "c" * 40, "t")}
    project = FakeProject([watched])
    sw.run(project, found, "c" * 40, "t", False, lambda iid: "s", decisions)
    method, _, payload = project.calls[0]
    text = payload["description"]
    assert method == "PUT" and "**1 Critical and 0 High findings are open**" in text
    assert "2 more are decided (below)" in text and "#### Decided (2)" in text
    assert "used in tests: Placeholder for the local database. (#13)" in text
    assert sw.reported_ids(text) == {6}
    assert len(project.calls) == 1  # fewer open findings: description only, no note
