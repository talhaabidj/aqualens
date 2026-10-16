# Science Gate kit

Keep a scientific score honest after the code is written. Extracted from AquaLens Earth Truth
(14 → 20 real Sentinel-2 scenes, physics invariants, NOAA lab truth), generalised for any code that
turns inputs into a published number: an EO index, a flood or drought score, an air-quality index,
a clinical risk score.

It gives you three things, all in one CI include:

1. **Golden cases**: frozen inputs, and the outputs a person approved (with tolerances).
2. **Invariants**: properties no reviewer can fake. A probability lies in [0, 1]; more rain
   never lowers a flood index; record greenness is never drought.
3. **Owner sign-off**: a merge request that moves approved values is blocked until a named code
   owner signs it off *after the latest push*. Agent-written commits (Duo flows, bots) always need
   that sign-off, and a re-baseline is a separate, reviewed change.

Exit codes: `0` pass · `1` an invariant fails · `4` invariants hold but approved values moved (a
warning on a merge request, a failure on the default branch).

## Adopt it (5 steps)

1. Add `science-gate.toml` at the repository root:
   ```toml
   scorer = "mypkg.model:score"          # inputs dict -> outputs dict
   invariants = "mypkg.checks:check"     # (inputs, outputs) -> [(name, passed, value, limit, detail)]
   cases = "truth/cases/*.json"
   expectations = "truth/expectations.json"
   [tolerance]
   score = 0.5                           # absolute, per output (default 0.01)
   ```
2. Put a few real input sets in `truth/cases/*.json`, then approve their outputs once:
   `PYTHONPATH=path/to/kit python -m science_gate_kit baseline`
3. Name the people who can sign off, in `.gitlab/CODEOWNERS`: `[Science] @you @colleague`.
4. Add a masked CI/CD variable `SCIENCE_GATE_TOKEN` (a `read_api` token; GitLab serves label
   history only to signed-in callers).
5. Include the component, and pin the kit:
   ```yaml
   include:
     - component: $CI_SERVER_FQDN/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/science-gate@<tag>
       inputs:
         governed_paths: ["mypkg/**/*", "truth/**/*", "science-gate.toml"]
         kit_ref: <tag>
   ```

A merge request that changes a governed path then shows the before/after table
(`reports/science-gate/summary.md`), and waits at the manual `science-gate` job. An owner reads the
table, approves it (or adds the `science-signoff` label after the latest push), and runs the job.

Example adopter: [`adopters/ndvi-drought`](../adopters/ndvi-drought), a Vegetation Condition Index
drought score (Kogan 1995) with 7 golden cases and 3 invariants.

Standard library only, Python 3.11+. MIT licence.
