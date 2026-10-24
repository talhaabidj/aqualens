# Agents judged by code: every number traced

The flows that read evidence and write notes (Upstream Analyst, Science Triage, Security Triage, the
proposal, fix and release flows) are advisory: a person reads the note and decides. The person should
not have to trust the note. `ci/agent_notes.py` reads every note an agent account has written on an issue
of this project, takes every number the note states, and looks for that number in the records the note
was written from. Nothing in the check is a model.

## What counts as a record

- the issue's title and description (CI writes them from a job's report), and the notes people and CI
  wrote before the agent's note;
- the artifacts and the log of every job those records or the note itself link (`report.json`,
  `summary.md`, the job output);
- the diff of every merge request those records or the note cite (code, not prose);
- the Earth Truth, watch and footprint reports of the last main pipeline before the note, because the
  agents are told to read them whether or not the issue links them;
- every repository file the note names, as it stood on `main` when the note was written.

A model's note never backs another model's note.

## What counts as a number

Every quantity in the note outside fenced code blocks. Not counted: URLs; issue, merge-request, job,
pipeline, session, statement and step references; dates, times and years; HTTP status codes; diff hunk
headers; file:line references; hashes, scene identifiers and other tokens that mix letters and digits;
long identifiers; list and table numbering; versions and package names. Numbers inside fenced code
blocks (a proposal's diff) are counted separately and not judged: they are what the agent proposes, not
what it claims about a record.

A number is **backed** when a record holds it at the precision the note used (`0.1` is backed by
`0.1000`), when a percentage's fraction is there (`56 %` by `0.56`), or when a count equals a JSON array's
length or a table's row count. Everything else is **unbacked** and listed with 40 characters of context
on each side, so a reader can see whether it is a count the agent derived, a rounding, a value from a
record the check did not reach, or an invention.

## What the first run found (24 October 2026, [job 17440618056](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17440618056))

79 agent notes on 13 issues. **1,158 numbers judged; 990 backed (85 %); 168 unbacked and listed**
([the list](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17440618056/artifacts/file/reports/agent-notes/summary.md)). 1,939 more numbers sit in code blocks.
By agent: Upstream Analyst 92 % of 247, Security Triage 87 % of 98, Science Triage 82 % of 657, Science
Fix Proposal 80 % of 95; Release Scribe Proposal, Science Fix, Release Scribe and Outcome Reporter 100 %
of 12, 25, 19 and 5.

What the unbacked list holds, read in full: values an agent took from an Earth Truth run that no record
of the issue links (the triage of #1 quotes the 16 October run's water values), counts an agent derived
("112 findings" where the records list them one by one), arithmetic it did ("(1402 − 1000) / 10 000 =
0.0402"), and a handful of estimates it labelled as such ("about 1280 DN"). No number was found that
contradicts a record. That is the honest state of the method, not a score: a check can only say where a
number was found, and the person who reads a note decides what an unbacked one means.

## Where it runs

The `agent-notes` job (govern stage) runs on the daily schedule, on request from the pipeline form, and
on a merge request that changes the check. It needs a read token because GitLab.com serves notes to
signed-in callers only; it writes `reports/agent-notes/summary.md`, `report.json` and metrics. GitLab not
answering ends as a warning (exit 3), never as a finding.

## Limits

- The check reads numbers, not statements. A sentence can be wrong with every number in it right; the
  Upstream Analyst's statement-by-statement review of a draft covers that for one kind of note.
- A record the agent read but nothing links (a job it found in the pipeline list, a page it opened) is
  outside the check, and its numbers show as unbacked.
- Coincidence can back a number: a `3` in a note is backed by any `3` in a thousand lines of log. The
  list of backed numbers in `report.json` names the record each was found in, so a reader can judge.
- Merge-request notes (Duo Code Review, Drift Explainer) are not checked yet; only issues are.
