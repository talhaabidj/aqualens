# GitLab Duo Agent Platform in AquaLens

AquaLens's lifecycle after the code is written runs on the GitLab Duo Agent Platform, in the
**assisted** mode: agents do the work (investigate, write the fix, explain the drift, draft the
release and the restatement), and a person starts and approves every step. No agent can merge,
approve, or edit the governed truth files ([`AGENTS.md`](../AGENTS.md)).

## The loop

```
Upstream Watch (daily schedule) ── evidence issue
   └─ Upstream Analyst ── provider change / science defect / real water change?
        └─ Science Triage ── ranked diagnosis + smallest fix plan        (a person approves)
             └─ Science Fix ── draft merge request, never merged
                  └─ Drift Explainer (on "ready") ── before/after on 20 reference scenes
                  └─ Duo Code Review (assign as reviewer)
                  └─ governed re-baseline merge request                   (a person directs)
                  └─ science-gate (manual job) ── owner sign-off after the latest push
        merge ── Restatement Writer ── public restatement text            (a person approves)
             └─ Release Scribe ── release notes + science changelog       (merge = release)
                  └─ deploy-production (manual) → monitor-production
                       └─ Outcome Reporter ── closing summary on the issue
```

## Flows, triggers and tool governance

Every flow is published to the AI Catalog from [`flows/`](../flows/) by the `catalog-sync` job and
enabled with its triggers from [`flows/triggers.toml`](../flows/triggers.toml). GitLab fires flow
triggers only for human actions. Each flow gets the smallest toolset that does its job; the table
is generated from the flow files by `python ci/duo_policy.py table`, and CI fails if it goes stale:

| Flow | Started by | Reads | Writes |
|---|---|---|---|
| Drift Explainer | merge_request_ready, mention | `get_merge_request`, `list_merge_request_diffs`, `list_all_merge_request_notes`, `get_repository_file`, `gitlab_api_get` | `create_merge_request_note` |
| Outcome Reporter | mention | `gitlab_api_get`, `get_issue`, `list_issue_notes`, `get_merge_request`, `list_all_merge_request_notes`, `get_job_logs` | `create_issue_note` |
| Release Scribe | mention | `get_issue`, `list_issue_notes`, `gitlab_api_get`, `get_merge_request`, `list_all_merge_request_notes`, `get_repository_file`, `list_repository_tree` | `create_branch`, `create_commit`, `create_merge_request`, `create_issue_note` |
| Restatement Writer | mention | `get_merge_request`, `list_all_merge_request_notes`, `get_issue`, `list_issue_notes`, `get_repository_file`, `gitlab_api_get` | `create_merge_request_note`, `create_issue_note` |
| Science Fix | mention | `get_issue`, `list_issue_notes`, `get_repository_file`, `get_repository_files`, `list_repository_tree`, `gitlab_blob_search` | `create_branch`, `create_commit`, `create_merge_request`, `create_issue_note` |
| Science Triage | mention, assign | `get_issue`, `list_issue_notes`, `get_repository_file`, `list_repository_tree`, `gitlab_blob_search`, `gitlab_api_get`, `list_commits` | `create_issue_note` |
| Upstream Analyst | mention | `get_issue`, `list_issue_notes`, `get_repository_file`, `list_repository_tree`, `gitlab_api_get`, `get_job_logs` | `create_issue_note` |

Nothing in any toolset can merge, approve, change labels, delete, push to the default branch, or
run commands; [`ci/duo_policy.py`](../ci/duo_policy.py) checks this on every change to a flow, the
agent or their triggers, along with "every trigger is a human action".
Science Fix and Release Scribe can create a branch, commit to it and open a merge request; their
commits are authored by the flow's service account, so the science gate always demands an explicit
owner sign-off for them.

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

## Not configured from this repository

These are project or group settings, or need a deployment, and are set in GitLab itself:

- the project's tool-governance policy for the flow service accounts (the toolsets above already
  limit each flow; the policy adds "always ask" for write tools on top);
- the foundational Security Review and Fix CI/CD Pipeline flows (started from the GitLab UI on a
  finding or a failed pipeline);
- starting a flow from CI through the Flows API, which needs a deployment token with the
  `ai_workflows` scope; until then every flow is started by a person, as the assisted mode requires.
