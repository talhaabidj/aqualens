# GitLab Duo Agent Platform in AquaLens

AquaLens's lifecycle after the code is written runs on the GitLab Duo Agent Platform, in the
**assisted** mode: agents do the work (investigate, write the fix, explain the drift, draft the
release and the restatement), and a person starts and approves every step. No agent can merge,
approve, or edit the governed truth files ([`AGENTS.md`](../AGENTS.md)).

## A go-ahead at every stage

Agents and flows propose, then stop. Each next step starts only when a person gives the go-ahead,
with an ordinary GitLab action wherever one fits: moving the issue to **In progress**, assigning it
to the next flow, marking the merge request ready, a label, a merge or a manual job.
A comment that mentions the next flow works too. GitLab fires these triggers only for people, never
for a bot, a service account or another flow. Flows that only read and
comment are **advisory** and their notes say so ("Advisory: no action taken."); nothing they post
moves the loop forward. The two flows that change the repository come in pairs: a proposal flow
posts exactly what will be committed, and the acting flow commits that, and only that, after a
science owner (or, for releases, a maintainer) gives the go-ahead after the proposal: by assigning
the issue to the acting flow, or by a reply that mentions it.

| Stage | Agent or CI proposes | Your go-ahead | Evidence |
|---|---|---|---|
| **Plan** | Upstream Watch (a schedule you turn on, or a pipeline you run) checks live scenes and files an evidence issue. Upstream Analyst (advisory) classifies it as soon as it is filed. | Upstream Analyst is started on every new evidence issue through the flows API and posts its classification (advisory). You read both, then move the issue to **In progress** to start Science Triage, or close it. | Development run: [#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7), [Upstream Analyst](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032352601). [`upstream-watch`](../.gitlab-ci.yml), [Upstream Analyst](../flows/upstream-analyst.yml). Earlier: [job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17179550433) → [#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1) |
| **Create** | Science Triage (advisory) posts the diagnosis and plan. Science Fix Proposal (advisory) posts the exact diff and tests. | You **assign the issue to Science Fix Proposal** to have the plan written as an exact diff, then **assign it to Science Fix** to have that diff committed and a draft MR opened (or comment `go-ahead on triage <link>` / `go-ahead on proposal <link>`). | Development run: [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032373011) → [proposal not approved](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032470614) → [revised](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032507660) → [MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68). [Science Fix Proposal](../flows/science-fix-proposal.yml), [Science Fix](../flows/science-fix.yml). Earlier, one-step design: [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1#note_4014649128) → [MR 42](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/42) |
| **Verify** | The MR pipeline runs the tests, Earth Truth (20 scenes, 87 checks), NOAA lab truth and the benchmark. Drift Explainer (advisory) explains the before/after when the MR is marked ready. | You read the pipeline, then **mark the draft MR ready**: Drift Explainer posts the before/after. | Development run: [before/after on MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034098013). [verify stage](../.gitlab-ci.yml), [Drift Explainer](../flows/drift-explainer.yml). Earlier: [before/after on MR 42](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/42#note_4014813119) |
| **Secure** | SAST, secret detection, dependency and container scanning, pip-audit, licence and lockfile gates. Security Watch reads GitLab's vulnerability report for the default branch and keeps one issue (label `security`) with the open Critical and High findings, grouped by source; filing it starts Security Triage (advisory) through the flows API, which says for each source what it is, whether it can be exploited here, and the fix or the decision to record. Duo Code Review (advisory) when you add it as a reviewer. | You **assign the issue to Science Fix Proposal** to have the fix written as an exact diff, then **to Science Fix** to have it committed in a draft MR; what the triage shows cannot be exploited is recorded the same way, as an entry in `ci/security-decisions.toml` with its reason, and your merge is the decision (this project's roles cannot dismiss findings in the vulnerability report). A failing gate blocks the merge. | Development run: [Duo Code Review on MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034101308). [secure stage](../.gitlab-ci.yml), [licence gate](../ci/licence_gate.py). Earlier: Duo Code Review [on MR 53](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/53) found a misregistration, filed as [#5](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/5) |
| **Package** | After a release merge: candidate images tagged by commit SHA, scanned, with SBOMs and the evidence bundle. | You read the scans and the bundle. Nothing is tagged or deployed before the release and deploy go-aheads. | Development run: [pipeline 2958005786](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2958005786). [package jobs](../.gitlab-ci.yml). Earlier: [pipeline 2948323373](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2948323373) |
| **Release** | Release Scribe Proposal (advisory) posts the notes and changelog. Release Scribe opens the release MR after your go-ahead. | You **assign the release issue to Release Scribe** (or comment `go-ahead on proposal <link>`), then you merge the release MR, run the manual `release` job, and run the manual `deploy-production` job. | Development run: [#8](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/8) → [MR 69](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/69) → [v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0). [Release Scribe Proposal](../flows/release-scribe-proposal.yml), [Release Scribe](../flows/release-scribe.yml), [`release` and `deploy-production`](../.gitlab-ci.yml). Earlier: [MR 51](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/51) |
| **Configure** | Changes to CI, flow triggers, the flow sandbox or the deployment arrive as merge requests, checked by the Duo policy. | You approve and merge the MR. GitLab reads the sandbox config from the default branch only. | Development run: [catalog-1.4.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2956854553). [agent-config.yml](../.gitlab/duo/agent-config.yml), [triggers.toml](../flows/triggers.toml), [deploy/gcp](../deploy/gcp/) |
| **Monitor** | monitor-production checks health and the physics on the deployed build, and production-health repeats that every day (both written; they run once a deployment exists, and none has run yet). Upstream Watch reports live-imagery failures as issues. Outcome Reporter (advisory) summarises when asked. | You decide the action: roll back, ask for triage, or close the issue. | Development run: [outcome on #7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4034152888), [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9). [monitor-production](../.gitlab-ci.yml), [Outcome Reporter](../flows/outcome-reporter.yml). Earlier: [#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1) |
| **Govern** | The go-ahead guard (`ci/goahead_guard.py`, job `goahead`) runs on every merge request pipeline: each commit authored by a flow's service account must follow a person's decision on that merge request or a linked issue that started the same flow (decision → "has started" → commit); it names the person and the requester, and fails the job otherwise (the merge request turns red; the person who merges stops). Then: The Earth Truth tool re-baselines the approved values when a science owner starts it. The science gate checks for the owner's sign-off after the latest push and a settled Earth Truth result. Restatement Writer (advisory) drafts the public notice when asked. Each release's approval ledger lists every go-ahead and every agent step behind it, chained with SHA-256 and checked against GitLab. | You run the manual `earth-truth-rebaseline` job, add `science-signoff`, run the manual `science-gate` job and merge. You approve the restatement text. | Development run: [re-baseline job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484107), [science-gate](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484106). [science gate](../ci/science_gate.py), [re-baseline](../ci/commit_rebaseline.py), [AGENTS.md](../AGENTS.md), [approval ledger v1.1.0](../backend/ledgers/v1.1.0.json) ([how](assisted_loop.md#approval-ledger)). Earlier: [science-gate on MR 58](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17186031299) |

Every go-ahead is something a person does in GitLab: a status change, an assignment, marking a
merge request ready, an approval, a comment, a label, a merge or a manual job. The approval ledger
records each one, and which agent started right after it. [`ci/duo_policy.py`](../ci/duo_policy.py) fails CI if a flow could change the repository before one, if a trigger is not a human action, or if a job that releases or deploys is not manual. The [development run](assisted_loop.md#development-run) took one real issue from live evidence to release v1.1.0 on 16 and 17 October, from the owner's account during development. The [reference run](assisted_loop.md#reference-run-the-owners-go-aheads-on-a-security-finding-22-october-2026) records each of the owner's go-aheads in one full loop on a real security finding (#13 to MR 150, 22 October). Earlier runs (13 and 14 October) used a one-step design, in which the reply approving a triage plan also started the commit, and were run from the owner's account during development.

```
Upstream Watch ── evidence issue with the satellite pictures
  └─ Upstream Analyst, advisory ── provider change / science defect / water change  (started by Upstream Watch)
  └─ Science Triage, advisory ── diagnosis + plan                   (you: move the issue to In progress)
       └─ Science Fix Proposal, advisory ── exact diff + tests       (you: assign the issue to it)
            └─ Science Fix ── commits the proposal, opens a draft MR  (you: assign the issue to it)
                 └─ MR pipeline: tests, Earth Truth, NOAA, scans     (you read the results)
                 └─ Drift Explainer, advisory ── before/after        (you: mark the MR ready)
                 └─ Duo Code Review, advisory                        (you add it as a reviewer)
                 └─ earth-truth-rebaseline (manual job), tool output   (you run it)
                 └─ science-signoff + manual science-gate            (you label, you run the job)
       merge                                                         (you merge)
  └─ Restatement Writer, advisory ── public notice                   (you ask for it; you approve the text)
  └─ Release Scribe Proposal, advisory ── notes                      (you: assign the release issue to it)
       └─ Release Scribe ── release MR        (you: assign the issue to it; then you merge)
            └─ candidate images, scans, evidence bundle
            └─ release (manual job)                                  (you run it)
            └─ deploy-production (manual job) → monitor-production   (you run it)
  └─ Outcome Reporter, advisory ── closing summary                   (you decide to close)
```

## The go-ahead guard

A prompt is not a control. The acting flows carry a GO-AHEAD CHECK and `ci/duo_policy.py` proves from
the repository that no flow can act before a go-ahead. The guard checks what actually happened, from
GitLab's own records, on every merge request pipeline (`ci/goahead_guard.py`, job `goahead`, read-only
token): for every commit authored by a flow's service account there must be a person's decision on this
merge request or on an issue it is linked to (a note, an assignment, a status change, marking it ready,
a review request or an approval) that started that same flow, in that order: decision → the flow's "has started" note → the commit. The job prints the match ("commit 6ca6b3d6 by Science Fix: person-note by
@talhaabidj1 on #12"), names the requester, and says when the requester and the go-ahead are the same
person (weaker separation of duties, stated, never hidden). A commit with no go-ahead fails the job and
turns the merge request red; at this project's role GitLab cannot be set to refuse the merge, so the person
who merges reads it and stops, as with `main-health`. It reads with the approval ledger's own reader, so the per-release ledger and the
per-merge-request guard agree. Planted-breach tests: `ci/test_goahead_guard.py`.

## The checks, tested by breaking them

The four checks in `ci/` that stand between an agent and the repository (`duo_policy.py`,
`goahead_guard.py`, `agent_notes.py`, `main_health.py`) have tests; mutation testing asks how well those
tests would notice if a check stopped working. The `mutation` job (`ci/pyproject.toml`,
`ci/mutation_report.py`; mutmut 3.8) rewrites each check one small change at a time (an operator flipped, a
constant moved, a branch removed) and runs the check's tests against every mutant. A mutant the tests fail
is killed; one they pass is a change the tests would let through.

First run in CI, 25 October 2026 ([job 17445956851](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17445956851); 2,612 mutants, about three minutes):

| Check | Mutants | Killed | Survived | No tests | Killed share | Floor |
|---|---|---|---|---|---|---|
| `duo_policy` | 715 | 590 | 123 (2 timeouts) | 0 | 82 % | 78 % |
| `goahead_guard` | 441 | 338 | 103 | 0 | 77 % | 71 % |
| `main_health` | 530 | 324 | 177 | 29 | 61 % | 56 % |
| `agent_notes` | 926 | 523 | 226 | 177 | 56 % | 51 % |

"No tests" is a mutant on a line no test reaches: the same gap as a survivor, shown apart because it
says where tests are missing rather than where they are weak.

A few mutants change side between runs (a timeout on one runner is a kill on another), so the shares
move by a point. The floors are the measured shares less five points; a check that falls under its floor fails the job, so
the tests may not quietly get weaker. Every run lists the survivors by check. Read honestly, they are of
three kinds: equivalent mutants (a change with no observable effect), wording of messages and reports that
no test pins, and real gaps. The largest block is `agent_notes`' network code (`raw_get_with`,
`artifact_texts`, `job_trace`, `latest_main_jobs`): 177 of its mutants sit on lines no test reaches, because
the tests inject fakes instead of calling GitLab. That is a known boundary, not a surprise, and it is why the
share is stated per check rather than as one number.

The job runs on request, on the schedule (as a warning, so a mutant that flips under runner load cannot
open `main-failing` and stop every merge request), and on a merge request that changes a check or its
tests, where it blocks. Locally:
`cd ci && mutmut run && mutmut results --all true > results.txt && cd .. && python ci/mutation_report.py
ci/results.txt reports/mutation` (the checks import each other by bare name, so mutmut runs inside `ci/`;
`duo_policy` reads the repository from its parent, so the job links `flows/`, `agents/`, `docs/`,
`.gitlab/duo`, `README.md` and `.gitlab-ci.yml` into `ci/` first).

## What waits for you, in one place

A go-ahead on a science change used to mean reading the issue, the merge request, its pipeline, the
Earth Truth job, the Drift Explainer note, the Duo review and the approval ledger. Two CI jobs
gather them ([`ci/decision_brief.py`](../ci/decision_brief.py)); both only read, and write
descriptions, never comments, so the approval ledger is unaffected:

- **Decision brief** (`decision-brief`, every science merge request pipeline): a block in the merge
  request description with the Earth Truth verdict, the public reference scores that move against
  the approved values, the NOAA and GLORIA lab-truth numbers next to the default branch's, and a
  checklist of the go-aheads given and still missing, each with the action that gives it.
- **Go-ahead inbox** (`go-ahead-inbox`, daily, after every merge to main, or on demand): one issue
  labelled `go-ahead-inbox` that lists every open issue and merge request (evidence, science
  question, release request, other work) with the next go-ahead it needs. It refreshes each science
  merge request's brief too. Go-aheads are marked ✅ and ⬜, not as a task list: GitLab logs a change
  to a task list as an edit by the description's author.

## Flows, triggers and tool governance

Every flow is published to the AI Catalog from [`flows/`](../flows/) by the `catalog-sync` job and
enabled with its triggers from [`flows/triggers.toml`](../flows/triggers.toml). GitLab fires flow
triggers only for human actions. Each flow gets the smallest toolset that does its job; the table
is generated from the flow files by `python ci/duo_policy.py table`, and CI fails if it goes stale:

| Flow | Started by | Reads | Writes |
|---|---|---|---|
| Drift Explainer | mention, MR marked ready | `get_merge_request`, `list_merge_request_diffs`, `list_all_merge_request_notes`, `get_repository_file`, `gitlab_api_get` | `create_merge_request_note` |
| Outcome Reporter | mention | `gitlab_api_get`, `get_issue`, `list_issue_notes`, `get_merge_request`, `list_all_merge_request_notes`, `get_job_logs` | `create_issue_note` |
| Release Scribe | mention, assignment | `get_issue`, `list_issue_notes`, `gitlab_api_get`, `get_merge_request`, `list_all_merge_request_notes`, `get_repository_file`, `list_repository_tree` | `create_branch`, `create_commit`, `create_merge_request`, `create_issue_note` |
| Release Scribe Proposal | mention, assignment | `get_issue`, `list_issue_notes`, `gitlab_api_get`, `get_merge_request`, `list_all_merge_request_notes`, `get_repository_file`, `list_repository_tree` | `create_issue_note` |
| Restatement Writer | mention | `get_merge_request`, `list_all_merge_request_notes`, `get_issue`, `list_issue_notes`, `get_repository_file`, `gitlab_api_get` | `create_merge_request_note`, `create_issue_note` |
| Science Fix | mention, assignment | `get_issue`, `list_issue_notes`, `get_repository_file`, `get_repository_files`, `list_repository_tree`, `gitlab_blob_search` | `create_branch`, `create_commit`, `create_merge_request`, `create_issue_note` |
| Science Fix Proposal | mention, assignment | `get_issue`, `list_issue_notes`, `get_repository_file`, `get_repository_files`, `list_repository_tree`, `gitlab_blob_search` | `create_issue_note` |
| Science Triage | mention, assignment, issue moved to In progress | `get_issue`, `list_issue_notes`, `get_repository_file`, `list_repository_tree`, `gitlab_blob_search`, `gitlab_api_get`, `list_commits` | `create_issue_note` |
| Security Triage | mention | `get_issue`, `list_issue_notes`, `get_repository_file`, `list_repository_tree`, `gitlab_blob_search`, `gitlab_api_get`, `list_commits` | `create_issue_note` |
| Upstream Analyst | mention | `get_issue`, `list_issue_notes`, `get_repository_file`, `list_repository_tree`, `gitlab_api_get`, `get_job_logs` | `create_issue_note` |

Nothing in any toolset can merge, approve, change labels, delete, push to the default branch, or
run commands; [`ci/duo_policy.py`](../ci/duo_policy.py) checks this on every change to a flow, the
agent or their triggers, along with "every trigger is a human action".
Science Fix and Release Scribe can create a branch, commit to it and open a merge request, and
only after a go-ahead: each is started only by a mention or an assignment, begins with a GO-AHEAD CHECK (find the
latest proposal, find a science owner's or maintainer's go-ahead posted after it, otherwise stop
with "No go-ahead: nothing changed"), and applies the proposal unchanged. Their commits are
authored by the flow's service account, so the science gate always demands an explicit owner
sign-off for them. The policy also accepts a `HumanInputComponent` approval step inside a flow, if
its answer goes back to a component that already ran (gitlab-org/gitlab#602355). AquaLens does not
use one, nor `require_tool_approval` on the acting agents (checked 19 October 2026): GitLab can
resume a paused flow (the resume API,
[gitlab-org/gitlab!229494](https://gitlab.com/gitlab-org/gitlab/-/merge_requests/229494)), but a
custom flow started by a mention pauses and then fails about 40 seconds after Approve, from the
session page or the API ([gitlab-org/gitlab#632998](https://gitlab.com/gitlab-org/gitlab/-/work_items/632998),
open, reproduced by several projects). A paused Science Fix could not finish. The go-ahead protocol
gives the same guarantee with GitLab actions, and every step of it is recorded in the approval
ledger.

## Where flows run

[`.gitlab/duo/agent-config.yml`](../.gitlab/duo/agent-config.yml) keeps each flow's runner session
as small and closed as GitLab allows. The flows work through GitLab API tools and run no code, so
the session uses GitLab's default executor image (which carries the sandbox runtime), installs
nothing (no `setup_script`, so nothing runs outside the sandbox with the triggering user's token),
and reaches only GitLab and the Duo Workflow Service: no extra domains, no package registries, no
Unix sockets. The policy check fails if any of that is loosened. GitLab reads this file from the
default branch only.

## Agent and MCP

- **Science Reviewer** ([`agents/science-reviewer.yml`](../agents/science-reviewer.yml)): answers
  questions in Duo Chat about why a score moved, read-only, quoting the repository, Earth Truth and
  the merge requests.
- **Water Analyst** ([`agents/water-analyst.yml`](../agents/water-analyst.yml)): answers a water
  manager's operational questions (what is at a WHO alert level now, how sure the satellite is,
  where to sample first, what was restated). With the AquaLens MCP server connected in an IDE or the
  Duo CLI it quotes live assessments, and GitLab asks the person to approve each MCP call; without it,
  it quotes the repository's verified reports and says it is not looking at live data. Read-only.
- **AquaLens MCP server** ([`docs/mcp.md`](mcp.md)): a read-only MCP endpoint of the AquaLens API, so
  Duo in an IDE or the CLI can quote real assessments, confidence, restatements and the sampling
  plan. [`.gitlab/duo/mcp.json`](../.gitlab/duo/mcp.json) connects a workspace to a local stack.
- **Duo Code Review**: an AI Catalog trigger on "assign reviewer" starts the foundational Code
  Review flow on a science merge request (it found the band-misregistration bug, #5).

## Skills and project rules

Every flow agent receives [`AGENTS.md`](../AGENTS.md) and the project skills in [`skills/`](../skills/)
through the optional `context:inputs.user_rule` and `context:inputs.workspace_agent_skills` inputs
(GitLab passes them to custom flows only when a flow asks; the policy check fails if one does not).
Each skill is a `SKILL.md` with a name and a description, loaded when a task matches it, and also
available as a slash command in the Duo CLI and the IDE extensions:

| Skill | Used for |
|---|---|
| [`earth-truth`](../skills/earth-truth/SKILL.md) | reading Earth Truth reports, exit codes, what "moved" means, what never to edit |
| [`governed-science-change`](../skills/governed-science-change/SKILL.md) | the path from evidence to sign-off, and when a go-ahead is valid |
| [`sentinel2-water-science`](../skills/sentinel2-water-science/SKILL.md) | Sentinel-2 L2A facts and the AquaLens indices, levels and confidence |
| [`public-restatement`](../skills/public-restatement/SKILL.md) | writing restatements residents can rely on |
| [`sci-footprint`](../skills/sci-footprint/SKILL.md) | measuring and reporting SCI and pipeline energy honestly |

Duo Code Review and Duo Chat in the GitLab UI do not load project skills (GitLab's limitation); the
agents there read the same rules from `AGENTS.md`.

## Observability

The API exports OpenTelemetry traces and metrics when `OTEL_EXPORTER_OTLP_ENDPOINT` is set
([`app/core/telemetry.py`](../backend/app/core/telemetry.py)). Each resource carries the attributes
GitLab Observability uses to link telemetry to code: `gitlab.project.id`, `gitlab.project.name`,
`service.version` (the deployed commit) and `deployment.environment.name`; `deploy-production`
sets them on Cloud Run and passes the endpoint when the CI variable exists. To use it, enable
Observability on the group (Observe → Setup, Developer role), set `OTEL_EXPORTER_OTLP_ENDPOINT` to
the group's OTLP endpoint, and optionally `GITLAB_OBSERVABILITY_EXPORT=traces,metrics,logs` so GitLab
also exports this project's pipelines as traces.

## Not configured from this repository

These are project or group settings, or need a deployment, and are set in GitLab itself:

- group Observability and its CI/CD variables (above);
- the project's tool-governance policy for the flow service accounts (the toolsets above already
  limit each flow; the policy adds "always ask" for write tools on top);
- the foundational Security Review and Fix CI/CD Pipeline flows (started from the GitLab UI on a
  finding or a failed pipeline). Turning on a foundational flow for a project needs the group's
  Maintainer or Owner role; with Developer access GitLab refuses it. Fix CI/CD Pipeline also commits
  a fix without asking first, so it would need a go-ahead step before it fits the assisted mode;
- nothing else: CI starts one flow itself. When Upstream Watch files a new evidence issue it starts
  Upstream Analyst through the flows API, with `CATALOG_SYNC_TOKEN` (the owner's token, a masked CI
  variable), on the schedule a person turned on. Upstream Analyst only posts a note, so no person's
  go-ahead precedes that run; the approval ledger records its note like any other agent note. Every
  other flow is started by a person's action.
