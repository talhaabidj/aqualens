# Outside Check: the same checks, pointed at other people's code

In May 2026 AquaLens read Sentinel-2 L2A values without ESA's BOA_ADD_OFFSET and every score
since 2022 was wrong while every test was green ([#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1)).
The same files, from the same provider, are read by other open-source projects, and the provider
still publishes no scale or offset for them ([microsoft/PlanetaryComputer#134](https://github.com/microsoft/PlanetaryComputer/issues/134)).
The Outside Check runs AquaLens's verification against a registered public project's own code.

## What it does

`backend/app/science/outside_check.py`, run by the `outside-check` CI job (the Run pipeline page
with the `outside_check` input, or a schedule):

1. Reads the registry `backend/truth/outside/registry.toml`: for each project, the file and the
   commit it is pinned at, the functions to extract, the Sentinel-2 tile, three points (a forest, a
   city, a lake) and one clear scene from before the offset (processing baseline 03.00).
2. Fetches the file at that commit, extracts only the named functions (by `ast`, verbatim; nothing
   else in the project is imported) and runs them unmodified on the old scene and on the newest
   clear scene of the tile, from Planetary Computer. They run in a child process with a scrubbed
   environment (`PATH`, `HOME`, locale and library data only): the other project's code never sees
   the job's token or any CI variable.
3. Compares their reflectance, band by band, with the production rule AquaLens uses
   (`app.services.satellite.planetary_provider.boa_add_offset_dn`: `(DN − 1000) / 10000` from
   baseline 04.00, `DN / 10000` before). A difference of 0.05 or more is the offset, not rounding.
   It also checks the physics: clear deep water must read under the Earth Truth dark-water limit
   (`DARK_NIR_P10_MAX`, 0.03) in near-infrared.
4. Fetches the same file on the project's default branch and says whether the function is still
   there, by hash.
5. Writes `reports/outside-check/report.json` and one markdown report per project, and files one
   evidence issue per finding (label `outside-check`, deduplicated by a fingerprint of the
   function's source): the tables, and a facts-only draft report for the upstream project. Every
   sentence of the draft is derived from the numbers (the size of the difference, whether it is the
   same on every reading, whether the function returns `raw / 10000`, whether deep water reads above
   the dark-water limit); a sentence whose condition the numbers do not meet is left out, and the
   suggested fix appears only when the difference is the baseline offset on every reading.
   A scene nobody could read (an outage, a missing library, a timeout) is **unread**, never "not
   found": this check watches for the upstream fix, so an outage must not look like one. One
   broken project does not stop the others: its error is recorded in `report.json`, and the run
   ends non-zero when a project failed or its newest scene was unread.
6. Asks Upstream Analyst (advisory: one note, no changes) to check every statement of the draft
   against the evidence.
7. A person decides whether to report it upstream and records the decision under `outside` in
   `backend/truth/watch_decisions.json` by merge request (key `<repo>:<path>`, with the
   `function_hash`, the upstream link, who and when). The next run lists it as known and files
   nothing. If the function changes upstream, the hash changes and it is a new finding.

Nothing leaves GitLab on its own. The person's go-ahead is the upstream report itself.

## Registered projects

| Project | File, commit | What is checked |
|---|---|---|
| [microsoft/Planetary-Explorer](https://github.com/microsoft/Planetary-Explorer) (MIT; "not a supported Microsoft product") | `planetary-explorer/container-app/agents/vision_tools.py` at `cadb0b0` (11 Aug 2026) | `_sample_reflectance_at_point`, which converts `sentinel-2-l2a` pixels with `raw * 0.0001` and feeds the NDVI-at-pin answer and `compare_temporal` for urban and general focus |

The finding behind this entry was made by hand first (22 October 2026, ten independent checks:
ESA product metadata, the physics of deep water, an independent provider's copy of the same
overpass, the platform's own harmonisation notebook, the function run verbatim); the check makes
it repeatable and watches for a fix.

## Limits

- It reads code, it does not run the other project's application; the evidence is the function's
  own output on real pixels.
- One tile and three points: enough to show the offset (0.1 in every band), not a survey of the
  project.
- A project is added by a person, by merge request; the check never searches for targets itself.
