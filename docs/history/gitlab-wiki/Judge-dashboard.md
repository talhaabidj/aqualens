The query blocks below ran on the GitLab wiki. GitHub does not run them. The page text is unchanged.

# Judge dashboard

Live views of the evidence, from GitLab's own records (GLQL). Every item opens without logging in.
The one-page judge path is [JUDGES.md](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/JUDGES.md); every go-ahead is linked in [docs/assisted_loop.md](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/docs/assisted_loop.md).

## Evidence the watches filed (Plan)

Upstream Watch runs the production science on live Sentinel-2 scenes every morning and files one issue per failure; the data provider contract files one per broken clause; Security Watch files the open Critical and High findings; main-health files one issue while main is red; the Outside Check files one per registered project whose Sentinel-2 reader is wrong on real pixels.

```glql
display: table
title: Earth Truth evidence (live scenes that failed a physics check)
fields: title, state, created, closed, labels
sort: created desc
limit: 20
query: type = Issue and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and label = ~"earth-truth"
```

```glql
display: table
title: Data provider contract
fields: title, state, created, closed
sort: created desc
limit: 10
query: type = Issue and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and label = ~"provider-contract"
```

```glql
display: table
title: Security findings (Security Watch)
fields: title, state, created, updated
sort: created desc
limit: 10
query: type = Issue and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and label = ~"security"
```

```glql
display: table
title: Main failing (opened the same morning, closed when main is green again)
fields: title, state, created, closed
sort: created desc
limit: 10
query: type = Issue and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and label = ~"main-failing"
```

```glql
display: table
title: Outside check, other Sentinel-2 readers
fields: title, state, created, updated
sort: created desc
limit: 10
query: type = Issue and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and label = ~"outside-check"
```

## Science changes (Create → Govern)

Every science issue; a fix reaches main only through a proposal, a person's go-ahead, Drift Explainer, Duo Code Review, the governed re-baseline, a sign-off after the latest push and the manual science gate.

```glql
display: table
title: Science issues
fields: title, state, created, closed, labels
sort: created desc
limit: 20
query: type = Issue and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and label = ~"science"
```

```glql
display: table
title: Merge requests merged in the last 7 days
fields: title, author, merged
sort: merged desc
limit: 30
query: type = MergeRequest and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and merged >= -7d
```

```glql
display: table
title: Open merge requests
fields: title, author, created, updated
sort: updated desc
limit: 10
query: type = MergeRequest and project = "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" and state = opened
```

## Where to read the rest

- Loops on record, each with its go-aheads: [JUDGES.md § Every loop on record](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/JUDGES.md#every-loop-on-record)
- Refusals on record: [docs/assisted_loop.md § Refusals](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/docs/assisted_loop.md#refusals-on-record)
- Approval ledgers (hash-chained, verified against GitLab): [backend/ledgers](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/tree/main/backend/ledgers)
- Pipelines (agent sessions run with source `duo_workflow`): [pipelines](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines)
- Footprint: [docs/green.md](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/docs/green.md)
