# Judging AquaLens: one page

AquaLens screens lakes and reservoirs for water-quality risk from Sentinel-2 satellite imagery and tells
drinking-water utilities where to send a lab sample first. **Path B · Assisted**, opted in to Most
Environmentally Impactful. Every link below opens without logging in.

## Why it exists

In May 2026 AquaLens's tests were green while every score since 2022 was wrong: ESA had added 1000 to
every Sentinel-2 value, and nothing in the pipeline looked at the real world
([#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1)).
After the code is written, the risk is not only in the code: the data provider and the water change too.
On GitLab, AquaLens checks its science against real satellite scenes and lab samples on every change, and
checks its data provider every day. Agents investigate and propose; a person gives the go-ahead.

## Assisted in 60 seconds: the data provider loop, 23 October 2026 (UTC)

| Time | What happened | Who acted | Link |
|---|---|---|---|
| 07:55 | A one-off audit found that Planetary Computer's Sentinel-2 files stopped marking empty pixels (from 17 April; every file since 5 June). The owner reported it to Microsoft with a reproduction. | the owner | [microsoft/PlanetaryComputer#513](https://github.com/microsoft/PlanetaryComputer/issues/513) |
| 09:04 | The check was made permanent: a written contract with the provider, checked on every lake Upstream Watch reads. | merge request, Duo Code Review, science gate | [MR 158](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/158) |
| 09:17 | Its first scheduled run caught the same change on its own: the marker is missing on 10 of 10 lakes; AquaLens is not affected (it masks empty pixels itself, 10 of 10). | Upstream Watch (CI) | [#14](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14), [job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17410321849) |
| 09:18 | Upstream Analyst checked every statement of the draft for the provider against the report, and noted that the run had no empty pixels to test the masking on. | Duo flow (advisory: one note) | [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14#note_4074799197) |
| 09:19 | Decision: keep it reported upstream and record it. | the owner | [decision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14#note_4074803220) |
| 09:40 | The decision went into the governed decisions file. | merge request, science gate | [MR 160](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/160) |
| 11:07 | The next run listed the change as known and filed nothing more. | Upstream Watch (CI) | [job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17413370104) |

Agents never decide here: the watch files evidence, the analyst only posts a note, and each change to the
repository waits for a person's go-ahead. More loops, every go-ahead linked:
[Check it yourself](README.md#check-it-yourself-no-login-60-seconds) and
[step by step](docs/assisted_loop.md).

## Our own change, caught by our own gate

The first run with the provider contract made the `upstream-watch` job use 76.7 % more energy
(90.7 J against its median of 51.3 J). The `green-report` job, which compares every job with the median of recent runs,
[raised the alarm](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17410321853).
[MR 163](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/163)
read the provider's files in parallel and once per scene; the next run used 65.3 J, +23.5 % on the
median of 52.9 J, under the 30 % alarm ([green-report](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17413370108)).
Footprint method and results: [docs/green.md](docs/green.md).

## Is the science right?

- **Earth Truth**, on every science change: the production science on 20 real Sentinel-2 scenes, 87
  physics checks, with a governed re-baseline and a manual science gate
  ([pipelines on main](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines?ref=main)).
- **Lab truth**: NOAA's Lake Erie survey (213 lab samples): 122 of 143 alert-level samples flagged, 20 of 70
  false alarms stated; out of sample on 559 GLORIA samples from 11 countries
  ([risk model](docs/risk_model.md)).
- **Refusals on record**: the science gate refused the agents' merge requests until a science owner
  signed off ([all of them](docs/assisted_loop.md#refusals-on-record)).

## What is not shown here

- AquaLens is advisory: it does not certify water safety or detect toxins.
- It is built by one person. The go-aheads in the development runs were given from the owner's account
  during development; the owner's own runs are marked as such
  ([reference run](docs/assisted_loop.md#reference-run-the-owners-go-aheads-on-a-security-finding-22-october-2026)).
- Microsoft has not answered #513 yet.
