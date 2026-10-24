"""Agents judged by code: every number an agent wrote, traced to a record no model wrote.

The flows that read evidence and write notes (Upstream Analyst, Science Triage, Security Triage, the
proposal, fix and release flows) are advisory: a person reads the note and decides. The person
should not have to trust it. This check reads every note an agent account wrote on an issue of this
project, takes every number the note states, and looks for that number in the records the note was
written from:

- the issue's title and description (written by CI from a job's report) and the notes people and
  CI wrote before the agent's note;
- the artifacts and the log of every job those records or the note itself link (``report.json``,
  ``summary.md``, the job output: all written by deterministic code);
- the diff of every merge request those records or the note cite (code, not prose);
- the Earth Truth, watch and footprint reports of the last main pipeline before the note (the agents
  are told to read them, whether or not the issue links them);
- every repository file the note names, as it stood on ``main`` when the note was written.

A number found there is **backed**; a number found nowhere is **unbacked** and is listed with its
context, so a reader sees exactly which figures the agent produced itself: a count it derived, a
rounding, or an invention. Numbers inside fenced code blocks (a proposal's diff) are counted but not
judged: they are what the agent proposes, not what it claims about a record. A model's note never
backs another model's note.

Not numbers: URLs; issue, merge-request, job, pipeline, session, statement and step references;
dates, times and years; HTTP status codes; diff hunk headers; hashes and scene identifiers (any token
mixing letters and digits); list and table numbering; versions. A percentage is backed by the same
percentage or by the fraction it came from; a decimal is backed at the precision the note used
(``0.1`` is backed by ``0.1000``); a count is backed by the same count, by a JSON array of that
length or by a table with that many rows.

This is a report, never a gate: an unbacked number is shown, not punished, because the person who
reads the note is the one who decides. Exit 0 when the report is written, 3 when GitLab could not be
read, 1 on any other error.

Usage::

    python ci/agent_notes.py [--project 87574631] [--report-dir reports/agent-notes] [--issue 16 ...]
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from approval_ledger import Get, Gone, LedgerError, Refused, default_get, get_all, token_get

PROJECT = "87574631"
WEB = "https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens"
AGENT_PREFIX = "ai-"
TEXT_SUFFIXES = (".md", ".json", ".txt", ".csv", ".xml", ".toml", ".yml", ".yaml", ".log")
MAX_TEXT_BYTES = 4_000_000
EXIT_OK, EXIT_ERROR, EXIT_UNREAD = 0, 1, 3
ATTEMPTS = (
    3  # a timed-out, 5xx or 429 read is retried after 2 and 4 seconds, then treated as unread
)

RawGet = Callable[[str], bytes]

# What is removed from a note before numbers are read (order matters: code and URLs first).
STRIP = [
    re.compile(r"```.*?```", re.S),  # fenced code: counted apart, not judged
    re.compile(r"https?://\S+"),
    re.compile(r"@@[^@\n]*@@"),  # diff hunk headers
    re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+(?:Z|[+-]\d{2}:\d{2})?)?"),  # dates, times
    re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b"),  # clock times
    re.compile(r"(?<![\w-])[#!]\d+\b"),  # #16, !177
    re.compile(
        r"\b(?:MR|job|jobs|pipeline|session|issue|commit|note|statement|step|row|clause|item|rule"
        r"|point|line|lines|page|gate|option|part|section)s?\s+(?:about\s+)?\d+(?:\s*[-\u2013]\s*\d+)?\b",
        re.I,
    ),
    re.compile(r"\bHTTP\s*\d{3}\b|\b(?:returned|got|answered|status)\s+\d{3}\b", re.I),
    re.compile(r"\b(?:19|20)\d{2}\b(?!\.\d)"),  # years
    re.compile(r"(?<=[\w./-]):\d+(?:[-\u2013]\d+)?\b"),  # file:line references
    re.compile(r"\b\d{7,}\b"),  # identifiers (vulnerability, note, session ids)
    re.compile(r"\b4\d\d (?:File )?Not Found\b"),  # HTTP errors in words
    re.compile(r"\b[A-Za-z][\w-]*-\d[\d.-]*\b"),  # package names with versions
    re.compile(r"\b\w*[A-Za-z_]\w*\d\w*\b|\b\w*\d\w*[A-Za-z_]\w*\b"),  # hashes, scene ids, B08
    re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?\d+[.)](?:\*\*)?\s", re.M),  # list numbering
    re.compile(r"\|\s*#?\s*\d+\s*\|"),  # table row numbers
    re.compile(r"\bv\d+(?:\.\d+)*\b"),  # versions
]
CODE_BLOCK = re.compile(r"```.*?```", re.S)
# A number may end a sentence ("77." or "56 %."); only a letter, a digit or a further decimal part
# ("1.2.3") disqualifies what follows. Thousands are grouped by commas; "3, 4" is two numbers.
NUMBER = re.compile(r"(?<![\w.])[-+\u2212]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s?%)?(?!\w|\.\d)")
SOURCE_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?(?!\w|\.\d)")
JOB_REF = re.compile(r"/-/jobs/(\d+)")
MR_REF = re.compile(r"(?:/-/merge_requests/|(?<![\w-])!|\bMR\s+)(\d+)\b")
FILE_REF = re.compile(
    r"`((?:[\w.-]+/)*[\w.-]+\.(?:py|yml|yaml|json|toml|md|ts|tsx|js|mjs|txt|cfg|ini|sh|sql|lock))`"
    r"|`((?:[\w.-]+/)*Dockerfile[\w.-]*)`"
)
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\r")


# ------------------------------------------------------------------------------- reading GitLab


def raw_get_with(token: str, api_v4: str, sleep: Callable[[float], None] = time.sleep) -> RawGet:
    """Bytes of a GitLab API path: with a token through urllib, otherwise through ``glab``."""

    def get(path: str) -> bytes:
        if token:
            request = urllib.request.Request(f"{api_v4}/{path}", headers={"PRIVATE-TOKEN": token})
            last: Exception | None = None
            for attempt in range(ATTEMPTS):
                if attempt:
                    sleep(2.0**attempt)
                try:
                    with urllib.request.urlopen(request, timeout=120) as response:
                        return response.read()
                except urllib.error.HTTPError as exc:
                    if exc.code in (401, 403):
                        raise Refused(f"GitLab refused {path}: {exc.code}") from exc
                    if exc.code == 404:
                        raise Gone(f"GitLab has no {path}") from exc
                    if exc.code < 500 and exc.code != 429:
                        raise LedgerError(f"GitLab answered {exc.code} for {path}") from exc
                    last = exc
                    if exc.code == 429:  # rate limited: wait as long as GitLab asks, then retry
                        retry_after = (
                            (exc.headers or {}).get("Retry-After") if exc.headers else None
                        )
                        if retry_after and str(retry_after).isdigit() and attempt < ATTEMPTS - 1:
                            sleep(min(float(retry_after), 60.0))
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    # A slow artifact download must not end the run: the caller treats the
                    # source as unread, and the figures it would have backed stay listed.
                    last = exc
            raise LedgerError(f"GitLab could not be read for {path}: {last}")
        done = subprocess.run(["glab", "api", path], capture_output=True, check=False)
        if done.returncode != 0:
            err = done.stderr.decode(errors="replace")
            if "404" in err:
                raise Gone(f"GitLab has no {path}")
            raise LedgerError(f"glab api {path}: {err[:200]}")
        return done.stdout

    return get


def default_raw_get() -> RawGet:  # pragma: no cover - environment
    token = os.environ.get("GOAHEAD_TOKEN") or os.environ.get("LEDGER_TOKEN") or ""
    api = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    return raw_get_with(token if (token or os.environ.get("CI")) else "", api)


def artifact_texts(raw_get: RawGet, project: str, job_id: int) -> dict[str, str]:
    """Every text file in a job's artifacts, by path; an empty dict when the job kept none."""
    try:
        blob = raw_get(f"projects/{project}/jobs/{job_id}/artifacts")
    except (LedgerError, Gone, Refused, OSError):
        return {}
    texts: dict[str, str] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for info in archive.infolist():
                if info.filename.endswith(TEXT_SUFFIXES) and info.file_size <= MAX_TEXT_BYTES:
                    texts[info.filename] = archive.read(info).decode("utf-8", errors="replace")
    except zipfile.BadZipFile:
        return {}
    return texts


def job_trace(raw_get: RawGet, project: str, job_id: int) -> str:
    """The job's log without terminal colour codes; empty when it cannot be read."""
    try:
        blob = raw_get(f"projects/{project}/jobs/{job_id}/trace")
    except (LedgerError, Gone, Refused, OSError):
        return ""
    return ANSI.sub("", blob[:MAX_TEXT_BYTES].decode("utf-8", errors="replace"))


def mr_diffs(get: Get, project: str, iid: int) -> list[str]:
    """The diffs of a merge request (code, not its description)."""
    try:
        changes = get(f"projects/{project}/merge_requests/{iid}/changes")
    except (LedgerError, Gone, Refused, OSError):
        return []
    return [c.get("diff") or "" for c in changes.get("changes") or []]


def main_sha_at(get: Get, project: str, when: str) -> str | None:
    """The commit on main that was current at ``when`` (ISO time)."""
    until = urllib.parse.quote(when)
    try:
        commits = get(
            f"projects/{project}/repository/commits?ref_name=main&per_page=1&until={until}"
        )
    except (LedgerError, Gone, Refused, OSError):
        return None
    return commits[0]["id"] if commits else None


MAIN_JOBS = ("earth-truth", "upstream-watch", "green-report")


def latest_main_jobs(get: Get, project: str, when: str) -> list[int]:
    """Ids of the science jobs in the last main pipeline updated before ``when``: the Earth Truth and
    watch reports an agent is told to read, whether or not the issue links them."""
    before = urllib.parse.quote(when)
    try:
        pipelines = get(f"projects/{project}/pipelines?ref=main&updated_before={before}&per_page=1")
        if not pipelines:
            return []
        jobs = get_all(get, f"projects/{project}/pipelines/{pipelines[0]['id']}/jobs")
    except (LedgerError, Gone, Refused, OSError):
        return []
    return sorted(j["id"] for j in jobs if j["name"] in MAIN_JOBS and j["status"] == "success")


def file_at(raw_get: RawGet, project: str, path: str, ref: str) -> str:
    """A repository file at a commit; empty when it did not exist there."""
    quoted = urllib.parse.quote(path, safe="")
    try:
        blob = raw_get(f"projects/{project}/repository/files/{quoted}/raw?ref={ref}")
    except (LedgerError, Gone, Refused, OSError):
        return ""
    return blob[:MAX_TEXT_BYTES].decode("utf-8", errors="replace")


# ------------------------------------------------------------------------------- numbers


@dataclass(slots=True)
class Figure:
    text: str
    value: float
    percent: bool
    decimals: int
    context: str
    backed: bool = False
    by: str = ""


def clean(text: str) -> str:
    for pattern in STRIP:
        text = pattern.sub(" ", text)
    return text


def _parse(raw: str) -> tuple[float, bool, int] | None:
    percent = raw.rstrip().endswith("%")
    core = raw.replace("%", "").replace(",", "").replace("\u2212", "-").replace("+", "").strip()
    if not core or core == "-":
        return None
    try:
        value = float(core)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value, percent, (len(core.split(".")[1]) if "." in core else 0)


def figures(note: str) -> list[Figure]:
    """Every number the note states outside code blocks, with 40 characters of context each side."""
    cleaned = clean(note)
    out = []
    for m in NUMBER.finditer(cleaned):
        parsed = _parse(m.group(0))
        if parsed is None:
            continue
        value, percent, decimals = parsed
        start, end = max(0, m.start() - 40), min(len(cleaned), m.end() + 40)
        context = " ".join(cleaned[start:end].split())
        out.append(Figure(m.group(0).strip(), value, percent, decimals, context))
    return out


def code_numbers(note: str) -> int:
    """How many numbers the note's fenced code blocks hold (reported, not judged)."""
    blocks = CODE_BLOCK.findall(note)
    return sum(1 for block in blocks for m in NUMBER.finditer(block) if _parse(m.group(0)))


def references(texts: Iterable[str]) -> tuple[set[int], set[int], set[str]]:
    """Job ids, merge-request iids and repository paths named in the texts."""
    jobs: set[int] = set()
    mrs: set[int] = set()
    paths: set[str] = set()
    for text in texts:
        jobs |= {int(j) for j in JOB_REF.findall(text)}
        mrs |= {int(m) for m in MR_REF.findall(text)}
        paths |= {a or b for a, b in FILE_REF.findall(text)}
    return jobs, mrs, paths


def source_values(texts: Iterable[str]) -> list[tuple[float, str]]:
    """Every number in the records, every JSON array length and every table's row count."""
    values: list[tuple[float, str]] = []
    for text in texts:
        for m in SOURCE_NUMBER.finditer(text):
            core = m.group(0).replace(",", "")
            try:
                value = float(core)
            except ValueError:
                continue
            if math.isfinite(value):
                values.append((value, core))
        if text.lstrip()[:1] in "[{":
            with contextlib.suppress(ValueError):
                _lengths(json.loads(text), values)
        for table in re.findall(r"(?:^\|.*\n?){3,}", text, re.M):
            rows = len(table.strip().splitlines()) - 2
            values.append((float(rows), f"a table of {rows} rows"))
    return values


def _lengths(node: Any, values: list[tuple[float, str]]) -> None:
    if isinstance(node, list):
        values.append((float(len(node)), f"an array of {len(node)}"))
        for item in node:
            _lengths(item, values)
    elif isinstance(node, dict):
        for item in node.values():
            _lengths(item, values)


def match(figure: Figure, values: list[tuple[float, str]]) -> Figure:
    """Backed when a record holds the value at the note's precision (or the fraction of a percentage)."""
    scale = 10**figure.decimals
    for value, where in values:
        if round(value * scale) == round(figure.value * scale):
            figure.backed, figure.by = True, where
            return figure
        if figure.percent and round(value * 100 * scale) == round(figure.value * scale):
            figure.backed, figure.by = True, f"{where} (as a fraction)"
            return figure
    return figure


# ------------------------------------------------------------------------------- the check


@dataclass(slots=True)
class NoteReport:
    issue: int
    note_id: int
    author: str
    created_at: str
    words: int
    url: str
    jobs: list[int]
    mrs: list[int]
    files: list[str]
    in_code: int = 0
    figures: list[Figure] = field(default_factory=list)

    @property
    def cited(self) -> int:
        return len(self.figures)

    @property
    def backed(self) -> int:
        return sum(1 for f in self.figures if f.backed)

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.update(cited=self.cited, backed=self.backed, unbacked=self.cited - self.backed)
        return d


def is_agent(note: dict[str, Any]) -> bool:
    return not note.get("system") and note["author"]["username"].startswith(AGENT_PREFIX)


class Sources:
    """Records fetched once and shared across notes."""

    def __init__(self, get: Get, raw_get: RawGet, project: str) -> None:
        self.get, self.raw_get, self.project = get, raw_get, project
        self.jobs: dict[int, list[str]] = {}
        self.mrs: dict[int, list[str]] = {}
        self.files: dict[tuple[str, str], str] = {}
        self.shas: dict[str, str | None] = {}
        self.pipelines: dict[str, list[int]] = {}

    def job(self, job_id: int) -> list[str]:
        if job_id not in self.jobs:
            texts = list(artifact_texts(self.raw_get, self.project, job_id).values())
            texts.append(job_trace(self.raw_get, self.project, job_id))
            self.jobs[job_id] = texts
        return self.jobs[job_id]

    def mr(self, iid: int) -> list[str]:
        if iid not in self.mrs:
            self.mrs[iid] = mr_diffs(self.get, self.project, iid)
        return self.mrs[iid]

    def main_jobs(self, when: str) -> list[int]:
        """The science jobs of the latest main pipeline that had finished before ``when``."""
        if when not in self.pipelines:
            self.pipelines[when] = latest_main_jobs(self.get, self.project, when)
        return self.pipelines[when]

    def file(self, path: str, when: str) -> str:
        if when not in self.shas:
            self.shas[when] = main_sha_at(self.get, self.project, when)
        sha = self.shas[when]
        if sha is None:
            return ""
        if (sha, path) not in self.files:
            self.files[(sha, path)] = file_at(self.raw_get, self.project, path, sha)
        return self.files[(sha, path)]


def check_issue(
    get: Get,
    raw_get: RawGet,
    project: str,
    issue: dict[str, Any],
    web: str = WEB,
    sources: Sources | None = None,
) -> list[NoteReport]:
    """Every agent note on one issue against the records it was written from."""
    sources = sources or Sources(get, raw_get, project)
    iid = issue["iid"]
    notes = sorted(
        get_all(get, f"projects/{project}/issues/{iid}/notes?sort=asc"),
        key=lambda n: n["created_at"],
    )
    reports: list[NoteReport] = []
    records = [issue.get("title") or "", issue.get("description") or ""]
    for note in notes:
        if not is_agent(note):
            if not note.get("system"):
                records.append(note["body"])
            continue
        body = note["body"]
        jobs, mrs, paths = references([*records, body])
        jobs |= set(sources.main_jobs(note["created_at"]))
        texts = list(records)
        for job in sorted(jobs):
            texts += sources.job(job)
        for mr in sorted(mrs):
            texts += sources.mr(mr)
        for path in sorted(paths):
            texts.append(sources.file(path, note["created_at"]))
        values = source_values(texts)
        reports.append(
            NoteReport(
                issue=iid,
                note_id=note["id"],
                author=note["author"]["username"],
                created_at=note["created_at"],
                words=len(body.split()),
                url=f"{web}/-/issues/{iid}#note_{note['id']}",
                jobs=sorted(jobs),
                mrs=sorted(mrs),
                files=sorted(paths),
                in_code=code_numbers(body),
                figures=[match(f, values) for f in figures(body)],
            )
        )
        # A model's note never backs another model's note: agent notes are not added to records.
    return reports


def run(get: Get, raw_get: RawGet, project: str, iids: list[int] | None = None) -> list[NoteReport]:
    issues = get_all(get, f"projects/{project}/issues?state=all")
    if iids:
        issues = [i for i in issues if i["iid"] in set(iids)]
    sources = Sources(get, raw_get, project)
    reports: list[NoteReport] = []
    for issue in sorted(issues, key=lambda i: i["iid"]):
        reports += check_issue(get, raw_get, project, issue, sources=sources)
    return reports


# ------------------------------------------------------------------------------- reporting


def totals(reports: list[NoteReport]) -> dict[str, Any]:
    by_agent: dict[str, dict[str, int]] = {}
    for r in reports:
        a = by_agent.setdefault(r.author, {"notes": 0, "cited": 0, "backed": 0, "in_code": 0})
        a["notes"] += 1
        a["cited"] += r.cited
        a["backed"] += r.backed
        a["in_code"] += r.in_code
    cited = sum(r.cited for r in reports)
    backed = sum(r.backed for r in reports)
    return {
        "notes": len(reports),
        "issues": len({r.issue for r in reports}),
        "cited": cited,
        "backed": backed,
        "unbacked": cited - backed,
        "in_code": sum(r.in_code for r in reports),
        "backed_share": round(backed / cited, 3) if cited else None,
        "by_agent": by_agent,
    }


def _agent_short(username: str) -> str:
    return username.removeprefix("ai-aqualens-").removesuffix("-gitlab-ai-hackathon")


def markdown(reports: list[NoteReport]) -> str:
    t = totals(reports)
    lines = [
        "# Agents judged by code: every number traced",
        "",
        f"{t['notes']} agent notes on {t['issues']} issues state **{t['cited']} numbers; {t['backed']} are "
        "found in a record no model wrote** (the issue's CI-written description, earlier non-agent notes, "
        "the linked jobs' artifacts and logs, cited merge-request diffs, the repository files the note "
        f"names as they stood at the time); {t['unbacked']} are not and are listed below with their "
        f"context. {t['in_code']} more numbers sit in fenced code blocks (proposed changes) and are not "
        "judged. A report, not a gate: the person who reads a note decides what an unbacked figure means "
        "(a derived count, a rounding, or an invention).",
        "",
        "| Issue | Agent | Note | Numbers | Backed | Unbacked | In code |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in reports:
        if not r.cited and not r.in_code:
            continue
        lines.append(
            f"| #{r.issue} | {_agent_short(r.author)} | [{r.words} words]({r.url}) | {r.cited} | "
            f"{r.backed} | {r.cited - r.backed} | {r.in_code} |"
        )
    lines += [
        "",
        "## By agent",
        "",
        "| Agent | Notes | Numbers | Backed | In code |",
        "|---|---|---|---|---|",
    ]
    for name, a in sorted(t["by_agent"].items()):
        share = f"{100 * a['backed'] / a['cited']:.0f} %" if a["cited"] else "n/a"
        lines.append(
            f"| {_agent_short(name)} | {a['notes']} | {a['cited']} | {a['backed']} ({share}) | {a['in_code']} |"
        )
    unbacked = [(r, f) for r in reports for f in r.figures if not f.backed]
    lines += ["", f"## Unbacked numbers ({len(unbacked)})", ""]
    if unbacked:
        lines += ["| Issue | Agent | Number | Context |", "|---|---|---|---|"]
        for r, f in unbacked:
            context = f.context.replace("|", "/")
            lines.append(f"| #{r.issue} | {_agent_short(r.author)} | `{f.text}` | {context} |")
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def write_reports(reports: list[NoteReport], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    doc = {"totals": totals(reports), "notes": [r.as_dict() for r in reports]}
    (report_dir / "report.json").write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    (report_dir / "summary.md").write_text(markdown(reports))
    t = doc["totals"]
    (report_dir / "metrics.txt").write_text(
        f"agent_notes_numbers {t['cited']}\nagent_notes_backed {t['backed']}\n"
        f"agent_notes_unbacked {t['unbacked']}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--project", default=PROJECT)
    parser.add_argument("--report-dir", type=Path, default=Path("reports/agent-notes"))
    parser.add_argument("--issue", type=int, action="append", help="only these issues (repeatable)")
    args = parser.parse_args(argv)
    token = os.environ.get("GOAHEAD_TOKEN", "")
    api = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    get = token_get(api, token) if token else default_get()
    try:
        reports = run(get, default_raw_get(), args.project, args.issue)
    except (Refused, LedgerError) as exc:
        print(f"agent-notes: GitLab could not be read: {exc}", file=sys.stderr)
        return EXIT_UNREAD
    write_reports(reports, args.report_dir)
    print(markdown(reports))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
