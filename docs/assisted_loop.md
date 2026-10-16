# The assisted loop, step by step

AquaLens runs its lifecycle after the code is written in the **Assisted** mode: agents and flows
propose, then stop, and a person gives the go-ahead for every next step. This page lists each step,
what to read before giving the go-ahead, and the exact go-ahead. The
[go-ahead table](duo_platform.md#a-go-ahead-at-every-stage) gives the same steps by lifecycle stage.

A go-ahead is always something a person does in GitLab:

- a **comment** that mentions the next flow and contains `go-ahead`, posted after the proposal it
  approves (the flows check that it comes from a science owner or maintainer in
  [`.gitlab/CODEOWNERS`](../.gitlab/CODEOWNERS), and otherwise stop with "No go-ahead: nothing changed");
- a **reviewer** added (Duo Code Review), a **label** (`science-signoff`), a **merge**;
- a **manual job** started from the pipeline page (`science-gate`, `release`, `deploy-production`).

Notes from advisory flows start with "Advisory: no action taken." and never start anything.

## Steps

| # | Stage | What proposes | Read before you act | Your go-ahead |
|---|---|---|---|---|
| 1 | Plan | Upstream Watch files an evidence issue (or a person files one from the Earth Truth template) | The failing checks, values and limits in the issue | Optional: `@ai-aqualens-upstream-analyst-gitlab-ai-hackathon` to classify it (advisory) |
| 2 | Plan | Upstream Analyst, advisory: provider change, science defect or real water change | Its table and "Next step" | `@ai-aqualens-science-triage-gitlab-ai-hackathon go-ahead on triage`, or close the issue |
| 3 | Create | Science Triage, advisory: diagnosis, ranked hypotheses, plan | The evidence table and the proposed change | `@ai-aqualens-science-fix-proposal-gitlab-ai-hackathon go-ahead on triage <link to the triage note>` |
| 4 | Create | Science Fix Proposal, advisory: the exact diff, tests and commit message | Every hunk of the diff; that nothing under `backend/truth/` or the invariant thresholds changes | `@ai-aqualens-science-fix-gitlab-ai-hackathon go-ahead on proposal <link to the proposal note>` |
| 5 | Create | Science Fix commits exactly the proposal and opens a draft MR | That the MR diff equals the proposal | Mark the MR ready when you want the pipeline results reviewed |
| 6 | Verify | MR pipeline: tests, Earth Truth (20 scenes), NOAA lab truth, benchmark | The pipeline and the Earth Truth summary | `@ai-aqualens-drift-explainer-gitlab-ai-hackathon explain the before/after` |
| 7 | Verify | Drift Explainer, advisory: which public scores move and why | The before/after table and its sign-off checklist | Add `duo-code-review-gitlab-ai-hackathon` as a reviewer (once per MR) |
| 8 | Secure | Duo Code Review, advisory; SAST, secrets and dependency scans | Each finding | Resolve or dismiss each finding |
| 9 | Govern | Re-baseline: the manual `earth-truth-rebaseline` job regenerates `expectations.json` with the Earth Truth tool and commits only that file to the MR branch, authored as you (it refuses if the MR changes `.gitlab-ci.yml`, `ci/` or `.gitlab/`) | The Drift Explainer before/after; after the job, that its commit changes only `backend/truth/expectations.json` | Run the manual `earth-truth-rebaseline` job on the MR pipeline |
| 10 | Govern | The science gate waits for the owner's sign-off after the latest push | The new pipeline after the re-baseline commit: Earth Truth passes | Add `science-signoff`, then run the manual `science-gate` job, then merge |
| 11 | Govern | Restatement Writer, advisory: the public notice | Every sentence and number | `@ai-aqualens-restatement-writer-gitlab-ai-hackathon` to draft it; you approve the text you will publish |
| 12 | Release | Release Scribe Proposal, advisory: release notes and changelog | The notes against the merged MRs | `@ai-aqualens-release-scribe-gitlab-ai-hackathon go-ahead on proposal <link>` |
| 13 | Release | Release Scribe opens the release MR with exactly that text | That the MR equals the proposal | Merge the release MR |
| 14 | Package | Candidate images by commit SHA, scans, SBOMs, evidence bundle | The container scan and the bundle | (nothing is promoted yet) |
| 15 | Release | The `release` job waits | The evidence bundle | Run the manual `release` job (tag and release page) |
| 16 | Release | `deploy-production` waits | The release page | Run the manual `deploy-production` job |
| 17 | Monitor | monitor-production checks health and live physics | Its job log | Decide: keep, roll back, or ask for triage |
| 18 | Monitor | Outcome Reporter, advisory: closing summary | The timeline | `@ai-aqualens-outcome-reporter-gitlab-ai-hackathon`; you close the issue |

## Reference run

The reference run is one full loop in which the science owner makes every go-ahead above
personally. Each row links the GitLab object that records it.

| # | Go-ahead | By | When (UTC) | Link |
|---|---|---|---|---|
| 1–18 | not run yet | | | |

Earlier runs (13 and 14 October 2026, issues #1, #3 and #5, merge requests !42, !53 and !58) used a
one-step design in which the reply approving a triage plan also started the commit, and were run
from the owner's account during development. They remain in the project history as earlier work.
