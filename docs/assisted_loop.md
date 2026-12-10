# The assisted loop, step by step

AquaLens runs its lifecycle after the code is written in the **Assisted** mode: agents and flows
propose, then stop, and a person gives the go-ahead for every next step. This page lists each step,
what to read before giving the go-ahead, and the exact go-ahead. The
[go-ahead table](duo_platform.md#a-go-ahead-at-every-stage) gives the same steps by lifecycle stage.

A go-ahead is always something a person does in GitLab:

- a **status change** (an evidence issue moved to In progress starts Science Triage);
- an **assignment** of the issue to the next flow (Science Fix Proposal, Science Fix, the release
  scribes), after the proposal it approves;
- marking a merge request **ready** (Drift Explainer starts);
- a **comment** that mentions the next flow and contains `go-ahead`, posted after the proposal it
  approves (the flows check that it comes from a science owner or maintainer in
  [`.gitlab/CODEOWNERS`](../.gitlab/CODEOWNERS), and otherwise stop with "No go-ahead: nothing changed");
- a **reviewer** added (Duo Code Review), a **label** (`science-signoff`), a **merge**;
- a **manual job** started from the pipeline page (`science-gate`, `release`, `deploy-production`).

Notes from advisory flows start with "Advisory: no action taken." and never start anything.

## Steps

| # | Stage | What proposes | Read before you act | Your go-ahead |
|---|---|---|---|---|
| 1 | Plan | Upstream Watch files an evidence issue with the satellite picture of each failing lake, and starts Upstream Analyst on it (or a person files one from the Earth Truth template) | The failing checks, values, limits and pictures in the issue | Nothing yet: the analyst runs on its own and only posts a note |
| 2 | Plan | Upstream Analyst, advisory: provider change, science defect or real water change | Its table and "Next step" | Move the issue to **In progress** (Science Triage starts), or close it |
| 3 | Create | Science Triage, advisory: diagnosis, ranked hypotheses, plan | The evidence table and the proposed change | **Assign the issue** to `@ai-aqualens-science-fix-proposal-gitlab-ai-hackathon` (or reply `go-ahead on triage <link>` to it) |
| 4 | Create | Science Fix Proposal, advisory: the exact diff, tests and commit message | Every hunk of the diff; that nothing under `backend/truth/` or the invariant thresholds changes | **Assign the issue** to `@ai-aqualens-science-fix-gitlab-ai-hackathon` (or reply `go-ahead on proposal <link>` to it) |
| 5 | Create | Science Fix commits exactly the proposal and opens a draft MR | That the MR diff equals the proposal | **Mark the MR ready** (Drift Explainer starts) |
| 6 | Verify | MR pipeline: tests, Earth Truth (20 scenes), NOAA lab truth, benchmark; Drift Explainer, advisory: which public scores move and why | The pipeline, the Earth Truth summary, the before/after table and its sign-off checklist | Add `duo-code-review-gitlab-ai-hackathon` as a reviewer (once per MR) |
| 7 | Secure | Duo Code Review, advisory; SAST, secrets and dependency scans | Each finding | Fix it, or merge a recorded decision with its reason (Security Watch, `ci/security-decisions.toml`) |
| 8 | Govern | Restatement Writer, advisory: the public notice | Every sentence and number | `@ai-aqualens-restatement-writer-gitlab-ai-hackathon` to draft it; you approve the text you will publish at deploy time |
| 9 | Govern | Re-baseline: the manual `earth-truth-rebaseline` job regenerates `expectations.json` with the Earth Truth tool and commits only that file to the MR branch, authored as you (it refuses if the MR changes `.gitlab-ci.yml`, `ci/` or `.gitlab/`) | The Drift Explainer before/after; after the job, that its commit changes only `backend/truth/expectations.json` | Run the manual `earth-truth-rebaseline` job on the MR pipeline |
| 10 | Govern | The science gate waits for the owner's sign-off after the latest push | The new pipeline after the re-baseline commit: Earth Truth passes | Add `science-signoff`, then run the manual `science-gate` job, then merge |
| 11 | Release | Release Scribe Proposal, advisory: release notes and changelog (started by assigning the release-request issue to it) | The notes against the merged MRs | **Assign the issue** to `@ai-aqualens-release-scribe-gitlab-ai-hackathon` (or reply `go-ahead on proposal <link>` to it) |
| 12 | Release | Release Scribe opens the release MR with exactly that text | That the MR equals the proposal | Merge the release MR |
| 13 | Package | Candidate images by commit SHA, scans, SBOMs, evidence bundle | The container scan and the bundle | (nothing is promoted yet) |
| 14 | Release | The `release` job waits | The evidence bundle | Run the manual `release` job (tag and release page) |
| 15 | Release | `deploy-production` waits | The release page | Run the manual `deploy-production` job |
| 16 | Monitor | monitor-production checks health and live physics | Its job log | Decide: keep, roll back, or ask for triage |
| 17 | Monitor | Outcome Reporter, advisory: closing summary | The timeline | `@ai-aqualens-outcome-reporter-gitlab-ai-hackathon`; you close the issue |

## Approval ledger

`/verified` draws each release's science fixes from its ledger
([`app/services/ledgers.py`](../backend/app/services/ledgers.py), `loops`): the lifecycle stages a fix
went through, the hours from the evidence issue to the merge and from the merge to the release, the
go-aheads a person gave (a person's action followed at once by an agent starting) and the agent runs,
then every step with a link to it in GitLab. For v1.1.0 the last fix, #7 to MR 68, took 9.8 hours
from evidence to merge (overnight included), with 7 go-aheads and 7 agent runs, and was released 30
minutes after the merge.

Every release has a ledger of the go-aheads behind it, built by
[`ci/approval_ledger.py`](../ci/approval_ledger.py) from the GitLab API. It covers the merge
requests merged since the previous version tag and the issues they close or that mention them,
and lists, in time order:

- what people did: opened an issue or merge request, commented, marked a merge request ready,
  requested Duo Code Review, added `science-signoff`, started a manual job, merged, released;
- what agents did: each agent run (the "has started" note right after the comment or review
  request that started it, so the ledger shows who started every agent), each agent note, each
  commit by an agent's service account, and Duo Code Review's approval when it finds nothing (the
  science gate never counts an agent's approval).

Each entry names the API path it was read from and holds a SHA-256 of what was read, chained to
the entry before it. The ledger shows what GitLab records: the scheduled Upstream Watch pipeline
files its evidence issues with the project owner's token, so GitLab lists the owner as their
author. Four rules are checked over the entries:

| Rule | Holds when |
|---|---|
| `merged-by-person` | A person merged every merge request. |
| `agent-commits-after-go-ahead` | Every commit by an agent came after a science owner in `.gitlab/CODEOWNERS` started that agent on the merge request or a linked issue. |
| `science-gate-passed` | Where the last pipeline of a merge request ran the science gate, it passed on that commit before the merge. |
| `released-by-person` | A person started the `release` job (pending until it has run). |

Where it runs:

- **Release pipeline:** `release-evidence` builds the ledger of the release it packages and adds
  it to the evidence bundle; a broken rule stops the release there.
- **Published ledgers:** after a release, the full ledger (with the `release` job) is committed as
  `backend/ledgers/v<version>.json`. The API re-checks its hash chain when it loads it and serves it
  on `/verified` and `/verified/releases/<version>`. The `approval-ledger` job reads every entry
  from GitLab again whenever a ledger or the script changes, and fails if any entry differs or if
  anything from before the ledger was built is missing. Later comments, and issues that mention an
  old merge request later, are not part of that release and are reported only as notes.
- **Work since the last release:** `build --version unreleased --commit <main>` builds the same
  ledger for the merge requests after the last tag. The `ledger-refresh` job rebuilds it every day
  (and on demand) with the footprint of every agent session behind it, and /verified serves the
  newest build once its hash chain checks out, as "Since v1.1.0, not released", with the release
  rule pending; `backend/ledgers/unreleased.json` is the committed fallback. The next release
  replaces it.

Check one yourself (read access to the project; `glab` signed in, or `LEDGER_TOKEN` with `read_api`):

```bash
python ci/approval_ledger.py verify backend/ledgers/v1.1.0.json
```

**v1.1.0** ([ledger](../backend/ledgers/v1.1.0.json)): 63 merge requests since the project moved to
GitLab, 468 entries, 53 agent runs and 9 agent commits (Science Fix in MR 42, MR 53, MR 58 and MR 68;
Release Scribe in MR 51 and MR 69). All four rules hold: 63 merges by a person, 9 of 9 agent commits
after a science owner's go-ahead, 12 of 12 science gates passed before the merge, and the release
job started by a person. Every entry matched GitLab when it was verified on 17 October 2026.

**Since v1.1.0, not released** ([ledger](../backend/ledgers/unreleased.json), up to `fd01476` on
main): the committed file is the copy of 19 October (38 merge requests, 710 entries, 123 agent
runs, 3 agent commits; three rules hold, the release rule pending). The `ledger-refresh` job rebuilds
it from GitLab every day and `/verified` shows the newest build, so the current counts are there, not
on this page.

## Refusals on record

A go-ahead only means something if its absence stops the work. On record so far (19 October 2026):

| What refused | Where | Why |
|---|---|---|
| The science gate, 4 runs | [MR 42](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/42): jobs [17180510951](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17180510951), [17181204158](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17181204158), [17181367642](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17181367642), [17181567708](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17181567708) | Science Fix's merge request had no science owner's sign-off after its latest push |
| The science gate, 4 runs | [MR 53](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/53): jobs [17182882480](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17182882480) (started by Science Fix itself), [17182963341](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17182963341), [17183175930](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17183175930), [17183227377](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17183227377) | the same |
| Science Fix Proposal | [#10](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/10#note_4040010655) | assigned without a go-ahead on a triage plan: "nothing to propose" |
| The science owner | [#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032470614), [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040736714) | a proposal not approved; a revised one was |
| The maintainer | [#8](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/8#note_4034119936) | release notes not approved until they were corrected |

The approval ledger records the go-aheads and the proposals; failed gate runs are in each merge
request's pipelines.

## Development run 4: a science question, and the gaps it found in the gate (23 October 2026)

Science issue [#12](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12) asked whether a scene that fails an Earth Truth physics check should still be
published as `high` confidence: the live Winam Gulf scene read bright in near-infrared (NIR p10
0.040, over the 0.03 limit) and nothing lowered its confidence. The decision, to add a confidence
reason, is the owner's own. The GitLab actions were taken from the owner's account during
development, so this counts as a development run, not a reference run. All times UTC.

| # | Stage | What was proposed or found | Go-ahead | When | Link |
|---|---|---|---|---|---|
| 1 | Plan | Science Triage, advisory: change nothing yet; one live scene is too little evidence; run the lab match-ups first | Set #12 to In progress (starts Science Triage) | 15:57 | [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12#note_4077872533) |
| 2 | Plan | Evidence, as the triage asked: on 758 NOAA and GLORIA lab match-ups, the 163 that fail the NIR check have larger chlorophyll errors (median \|log10\| 0.430 vs 0.288, p 0.0017); 101 of them were published as `high` | — | 16:03 | [evidence](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12#note_4077892969) |
| 3 | Create | Owner's decision: a failed NIR check lowers confidence one level; score and level never move | **Go-ahead to Science Fix Proposal** | 16:46 | [go-ahead](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12#note_4078221829) |
| 4 | Create | Science Fix Proposal, advisory: the exact diff and six tests | Applied it to main and ran it: tests pass, Earth Truth moves only Nasser (medium → low) | 16:53 | [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12#note_4078269086) |
| 5 | Verify | **The review found the gate's own gap:** `confidence.py` and `hazard.py` decide published values but were outside the governed paths, so this change would have merged with no science gate and turned main red. Fixed first, with a test that keeps the governed paths, the code owners and the science core equal. Duo Code Review: the new test did not run when only its inputs changed; fixed | Merged | 17:50 | [MR 169](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/169) |
| 6 | Create | — | **Second go-ahead to Science Fix**, with the review results and four instructions | 17:50 | [go-ahead](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12#note_4078591631) |
| 7 | Create | Science Fix opened draft MR 170; its code equals the reviewed proposal line for line | Added the 1.1.0 history entry (no version bump); marked ready | 18:08 | [MR 170](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/170) |
| 8 | Verify | Drift Explainer, advisory: only Nasser's confidence moves; no score or level on 20 scenes | Asked for Duo Code Review | 18:10 | [drift](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/170#note_4078703675) |
| 9 | Secure | Duo Code Review: (a) the description said `version.py` was untouched; (b) should the check skip shoreline pixels? Measured, not assumed: the two pixel sets differ by at most 0.0023 on 20 scenes and are the same on 758 match-ups; the reason is in the code | Description corrected; measurement posted | 18:58 | [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/170#note_4078967059), [measurement](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/170#note_4078983663) |
| 10 | Release | `earth-truth-rebaseline`: one approved value moves (Nasser confidence medium → low). **The `dco` job refused its commit**: the job committed in the owner's name without a sign-off, missed since the DCO check came in on 21 October. Remediated here; fixed for every future run in MR 171 | **Started the re-baseline**, read its commit | 18:59 | [job 17425341265](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17425341265), [MR 171](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/171) |
| 11 | Secure | Duo Code Review: the description still said the re-baseline happens elsewhere; corrected. Final review: nothing to comment on | — | 19:39 | [final review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/170#note_4079224428) |
| 12 | Release | Science gate: "signed off by science owner … after the latest push; Earth Truth pass" | **`science-signoff`, gate, merge**; #12 closed | 19:48 | [merge 9397cb7f](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/commit/9397cb7feb11fd96bbdad47212dfef35bd597f50) |

What changed for the public: confidence only. On the lab match-ups 101 assessments go from high to
medium and 62 from medium to low; no score and no level moves. AquaLens has no public deployment
yet, so no published assessment carries the old confidence and nothing is restated.

What the loop found besides the fix: two gaps in the governance itself (an ungoverned file that
moves public values, and an unsigned re-baseline commit), each closed in its own reviewed merge
request with a test, before or during the change that exposed it.

## Reference run: the owner's go-aheads on a security finding (22 October 2026)

One full loop on a real finding, every go-ahead given by the owner (@talhaabidj1): the
hackathon's own Assisted example, an agent flags a vulnerability, proposes a fix and waits. Security
Watch had [#13](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13) open with **3 Critical and 65 High** findings on main. After the loop:
**1 Critical and 56 High**, all in the Debian base packages of the `api` image, for which Debian has
published no fix yet; 14 findings are recorded as decisions with their reasons. Each row links the
GitLab object that records the go-ahead.

| # | Stage | What was proposed | Go-ahead | When (UTC) | Link |
|---|---|---|---|---|---|
| 1 | Plan | Security Watch: 3 Critical, 65 High open on main | Asked Security Triage to read them | 05:55 | [request](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4065169457) |
| 2 | Create | Security Triage, advisory: the 8 `undici` findings (2 Critical) are real but reach only test tools, and a fixed version exists; `braces` and `picomatch` are lint-only; one code finding is a false positive; 57 are Debian base packages with no fix | **Assigned the issue to Science Fix Proposal** | 06:28 | [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4065192678), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4065308739) |
| 3 | Create | Science Fix Proposal, advisory: two recorded decisions as an exact diff (it does not write lockfiles) | Checked the file had not changed since the agent read it. **Assigned the issue to Science Fix** | 06:38 | [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4065315892), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4065354441) |
| 4 | Create | Science Fix committed exactly the proposal in draft MR 150 | Checked the diff equals the proposal. Had `undici` raised to 8.12.3 (a lockfile is regenerated, never written by an agent): only its lines changed, its hash matches the npm registry | 08:25 | [MR 150](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/150), [commit 5419ebb](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/commit/5419ebb965be074c88d57fea5e7e7b818bfc0cde) |
| 5 | Verify | Pipeline: every check passed; Drift Explainer, advisory: no science change | **Marked MR 150 ready**, asked for Duo Code Review | 08:26 | [ready](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/150#note_4066025465) |
| 6 | Secure | Duo Code Review: the description still said `undici` was not in the change (it cannot read lockfiles), and the `pnpm why` evidence should be on record. Both fixed; its second review found nothing | **Merged** | 11:41 | [evidence](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/150#note_4067339680), [merge commit c78a5cd](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/commit/c78a5cdc599e154087d384fc7c1ea3af2a092ed6) |
| 7 | Monitor | Security Watch refreshed #13: 1 Critical, 56 High, none with a fix | Kept #13 open as the watch issue for those 57 | 11:53 | [decision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4067518527) |

## Development run 3: a security finding, the rules' own example (19 October 2026)

An agent flags a vulnerability, proposes a fix and waits for a go-ahead before committing: the
hackathon's own Assisted example, on real findings. Security Watch filed
[#13](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13) at 14:53 UTC with 17 Critical and 95 High findings open on main
(none had been triaged). The first fix was merged at 15:44, the recorded decisions at 17:01. Run from
the owner's account during development; every go-ahead was given after reading what the step proposed.

| # | Stage | What proposed | Go-ahead given | Link |
|---|---|---|---|---|
| 1 | Secure | Security Watch read the vulnerability report and filed one issue, grouped by source | Asked Security Triage (it was enabled minutes after the issue was filed) | [#13](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13), [request](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4043558361) |
| 2 | Secure | Security Triage, advisory: 41 findings, all 6 Criticals among them, come from a stale npm lockfile nothing installs; 12 are placeholders and false positives; the image's Debian packages have no fix yet | Checked that nothing reads the lockfile. **Assigned the issue to Science Fix Proposal** | [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4043612263), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4043628333) |
| 3 | Create | Science Fix Proposal: delete `frontend/package-lock.json`, nothing else | **Assigned the issue to Science Fix** | [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4043650979), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4043721998) |
| 4 | Create | Science Fix committed exactly that and opened a draft MR that relates to the issue (one issue holds every finding) | **Marked the MR ready**: Drift Explainer: no science change | [MR 100](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/100), [ready](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/100#note_4043813500), [Drift](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/100#note_4043824938) |
| 5 | Secure | Duo Code Review, advisory: nothing to comment | Merged (15:44). Security Watch then showed 11 Critical and 60 High | [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/100#note_4043850463) |
| 6 | Govern | The triage asked a person to dismiss the 12 placeholders and false positives in the vulnerability report | **Refused by GitLab**: this project's role cannot dismiss findings. Decisions are now recorded in `ci/security-decisions.toml`, merged by a person | [MR 102](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/102) |
| 7 | Secure | Security Triage again, advisory: the 12 decisions as entries for that file, with ids and reasons; `fflate` traced to the unused `@vercel/og` | **Assigned the issue to Science Fix Proposal** | [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4044229994), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4044247404) |
| 8 | Create | Science Fix Proposal answered the first triage note and proposed nothing | **Not used.** Gave the go-ahead again, linking the right note; the flows now read the newest note ([MR 105](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/105)) | [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4044256567), [go-ahead](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4044300468) |
| 9 | Create | Science Fix Proposal: the five entries, each id checked against the issue | **Assigned the issue to Science Fix** | [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4044308165), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13#note_4044311628) |
| 10 | Create, Verify | Science Fix committed the entries; Drift Explainer: no science change; Duo Code Review: nothing to comment | Checked every id against its finding. **Marked ready**, merged (17:01) | [MR 106](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/106), [Drift](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/106#note_4044348626), [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/106#note_4044365072) |
| 11 | Secure | The triage's lockfile step needs pnpm, which an agent cannot run | A person removed the unused dependency, and with it `fflate` | [MR 104](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/104) |

What the run found in the lifecycle itself, each fixed at its cause: a security fix MR must not close
the shared issue (Duo Code Review on MR 98), dismissals are not possible with this role (MR 102), and a
flow could answer an older note than the newest (MR 105). Left open on purpose: `braces` (High, no fixed
release yet) and the API image's Debian packages (no fix yet; accepted for now, re-triaged when one
lands).

## Development run 2: native go-aheads (19 October 2026)

The same loop with the go-aheads as GitLab actions (a status change, assignments, marking ready),
on [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9), a real failure Upstream Watch had reported for two days. From the
request to the analyst (08:32 UTC) to the merge (09:17 UTC): 45 minutes, 7 agent runs, one proposal
rejected and revised. Run from the owner's account during development; every go-ahead was given
after reading what the step proposed.

| # | Stage | What proposed | Go-ahead given | Link |
|---|---|---|---|---|
| 1 | Plan | Upstream Watch (daily schedule) kept reporting Winam Gulf `dark_water_nir_p10` 0.040 vs 0.030 on [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9) since 17 October | Asked Upstream Analyst (the issue predates the automatic analysis) | [request](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040610115) |
| 2 | Plan | Upstream Analyst, advisory: most likely a real water or optical condition; the three daily runs are one measurement of the same 14 October scene | Decided: field sample for the water; triage the watch re-filing one scene. **Moved the issue to In progress** | [analysis](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040642629), [decision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040647630), [status](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040647920) |
| 3 | Create | Science Triage (started by the status change), advisory: no science change; a scene key so one scene is filed once, with tests | Approved, with paging; follow-up [#12](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12) for the confidence guard. **Assigned the issue to Science Fix Proposal** | [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040662281), [decision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040664379), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040664715) |
| 4 | Create | Science Fix Proposal (started by the assignment), advisory: the exact diff and 9 tests | **Not approved**: an error-only report would go silent for ever; asked for an empty key there | [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040711339), [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040736714) |
| 5 | Create | Revised proposal: empty key for error-only reports, 3 more tests | Approved. **Assigned the issue to Science Fix** | [revision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040790779), [approval](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040792906), [assignment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040793089) |
| 6 | Create | Science Fix (started by the assignment) committed exactly the revision and opened a draft MR | Checked the diff (2 files) and ran its tests | [MR 94](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94) |
| 7 | Verify | MR pipeline (Earth Truth, NOAA, GLORIA); decision brief in the MR description | **Marked the MR ready**: Drift Explainer started | [ready](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94#note_4040814961), [before/after: no score moves](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94#note_4040825058) |
| 8 | Secure | Duo Code Review, advisory: nothing to comment | Requested the review | [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94#note_4040889281) |
| 9 | Govern | The science gate waited for the owner's sign-off | Added `science-signoff`, ran the manual `science-gate`, merged | [gate](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17278054119), [MR 94 merged 09:17 UTC](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94) |
| 10 | Monitor | The triaged scene recorded on the closed issue, so it is not filed again; Outcome Reporter, advisory: merged, not in a release or production yet | Asked for the closing summary | [scene key](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040914698), [outcome](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040923351) |

## Development run

One full loop on GitLab, 16 and 17 October 2026, with the flows as they are now. It was run from
the owner's account during development; every go-ahead was a comment, a label, a manual job or a
merge given after reading what the step proposed. The reference run above is the owner's own.

| # | Stage | What proposed | Go-ahead given | Link |
|---|---|---|---|---|
| 0 | Configure | After MR 66 merged, tag `catalog-1.4.0` waited for `catalog-sync` and `catalog-enable` to publish and enable the new flows. `catalog-enable` read the tag's older mapping and skipped four flows (fixed in MR 67) | Ran both manual jobs; enabled the four flows from `main`'s mapping | [pipeline](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2956854553) |
| 1 | Plan | Upstream Watch (scheduled pipeline) filed live evidence: Winam Gulf fails `dark_water_nir_p10` (0.040 vs 0.030) | Asked Upstream Analyst | [#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7) |
| 2 | Plan | Upstream Analyst, advisory: most likely a real water change; the report lacks NDCI, NDTI and confidence reasons | Decided: field sample for the water; triage scoped to the evidence gap | [analysis](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032352601), [decision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032358493) |
| 3 | Create | Science Triage, advisory: record per-lake diagnostics in Upstream Watch reports, evidence only | `go-ahead on triage` | [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032373011), [go-ahead](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032378486) |
| 4 | Create | Science Fix Proposal: exact diff and tests | **Not approved**: applied it to `main`, `mypy --strict` failed twice | [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032442616), [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032470614) |
| 5 | Create | Revised proposal with both typing errors fixed | Applied and checked locally, then `go-ahead on proposal` | [revised](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032507660), [go-ahead](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4034081654) |
| 6 | Create | Science Fix committed exactly the proposal (service account) and opened a draft MR | Compared the MR files with the proposal (identical), marked ready | [MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68) |
| 7 | Verify | MR pipeline; Drift Explainer, advisory: no public score moves, all 20 scenes pass | Read both | [Earth Truth job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484102), [before/after](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034098013) |
| 8 | Secure | Duo Code Review: no findings, two points to confirm | Confirmed both against the code | [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034101308) |
| 9 | Govern | `earth-truth-rebaseline`: "The approved values did not move; nothing to commit." | Ran the manual job | [job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484107) |
| 10 | Govern | Science gate: agent-written commit, needs the owner's sign-off after the latest push | `science-signoff`, ran `science-gate`, merged | [gate](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484106) |
| 11 | Release | Release Scribe Proposal: notes for MR 68 (twice; the first had placeholders) | Supplied the missing facts, then `go-ahead on proposal` | [#8](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/8), [proposal](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/8#note_4034125315) |
| 12 | Release | Release Scribe opened the release MR with exactly that text; Duo Code Review found one inconsistent count | Fixed the count, merged | [MR 69](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/69) |
| 13 | Package | Candidate images by commit SHA, container scan, evidence bundle | Read them; ran the manual `release` job | [pipeline](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2958005786), [v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0) |
| 14 | Monitor | Outcome Reporter, advisory: not in production yet (no deployment) | Left #7 closed; deployment follows on Google Cloud | [outcome](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4034152888) |
| 15 | Monitor | The next scheduled Upstream Watch filed #9 with the new Diagnostics table | Left open for the next loop | [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9) |

Earlier runs (13 and 14 October 2026, issues #1, #3 and #5, MR 42, MR 53 and MR 58) used a
one-step design in which the reply approving a triage plan also started the commit, and were run
from the owner's account during development. They remain in the project history as earlier work.
