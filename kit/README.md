# Science Gate Kit

Compare a model's outputs with reviewed reference values and check domain rules
on every run. A score can be physically plausible and still be wrong. The kit
reports both kinds of change, with a JSON report for CI and a Markdown table
for reviewers.

Python 3.11 or newer. MIT licence. The core uses only the standard library.
Checks run locally. Only the optional GitLab owner gate needs network access.

## Install and try a check

In a fresh virtual environment, install the versioned wheel from
[GitHub Releases](https://github.com/talhaabidj/aqualens/releases/tag/science-gate-kit-v1.1.0).

```sh
python -m pip install https://github.com/talhaabidj/aqualens/releases/download/science-gate-kit-v1.1.0/science_gate_kit-1.1.0-py3-none-any.whl
science-gate --version
```

For offline use, download the wheel, source archive and SHA256SUMS from that
release. Run `shasum -a 256 -c SHA256SUMS` in the download directory, then
`python -m pip install --no-index ./science_gate_kit-1.1.0-py3-none-any.whl`.
The source archive includes the examples and tests. Extract it and change
into its top-level directory, or run these commands from `kit/` in a checkout
after `python -m pip install .`.

```sh
science-gate check --config examples/basic/science-gate.toml
cat reports/science-gate/summary.md
```

The example converts 25% to 0.25. In a scratch copy, change the input in
`examples/basic/truth/cases/quarter.json` to 50. The result stays in range
but moves from 0.25 to 0.5, so the command exits with 4. Try 125 to see the
unit interval rule fail with exit 1. Restore the original input afterwards.
See the [solar and atmospheric pressure examples](examples/README.md) for
checks against two scientific libraries.

## Add a model

Place a `science-gate.toml` file beside your Python module or package.

```toml
scorer = "mypkg.model:score"
invariants = "mypkg.checks:check"  # optional
cases = "truth/cases/*.json"
expectations = "truth/expectations.json"

[tolerance]
score = 0.5
```

- Paths are relative to the config. Put one JSON object per file in the cases
  directory. Use unique filename stems, even with recursive globs. Keep the
  expectations file outside the glob.
- `score(inputs)` returns a nonempty flat dict with string keys and finite
  numbers, strings or booleans. Convert array scalars to Python types.
  Use an explicit category for missing data. Duplicate JSON keys, NaN and
  infinities are rejected.
- `check(inputs, outputs)` yields `science_gate_kit.truth.Check` objects or
  tuples of `(name, passed, value, limit, detail)`. The last field is optional.
  Use a Python boolean for the decision and finite numbers for value and limit.
- Numeric tolerances are inclusive, absolute and nonnegative. The default is
  0.01. Use 0 for exact comparisons. Choose tolerances in the units of each
  field. Strings and booleans are exact. The TOML controls the comparison.
  The tolerance in a generated baseline records the setting at that time.
- Only run trusted configurations. Importing scorers executes Python code.
  Keep credentials out of test jobs, use synthetic or publishable inputs and
  review reports before sharing. Reports contain model outputs.

Run `science-gate baseline` locally to write candidate expectations. This
replaces the configured file if every invariant passes. Check each result
against independent evidence and review the diff before committing it.
Never regenerate expectations automatically to clear a CI failure.

## CI and reports

Run `science-gate check` or `python -m science_gate_kit check`. Both write
`report.json` and `summary.md` under `reports/science-gate/` in the current
working directory. Use a fresh `--report-dir` for each concurrent run. Check
the exit code first. A process interruption or a filesystem error can prevent
report updates.

| Exit | Meaning | Review action |
| --- | --- | --- |
| 0 | All checks passed | Review the changes as usual |
| 1 | Invariant failed or check could not run | Inspect failures and stderr |
| 2 | CLI usage error | Fix the command |
| 4 | Added or removed case, missing baseline or changed output | Investigate the diff before approving a new baseline |

An empty suite fails. Invariant failures take precedence over changed values.
Protect the configuration, tests, expectations and CI with code review. A
passing comparison alone cannot establish scientific accuracy.

### Optional GitLab owner gate

The separate `science-gate gate` command is for GitLab merge request pipelines.
The GitHub wheel works independently of GitLab. This component needs a
GitLab project and a pinned **GitLab** revision containing the component and kit.

1. List the people who can sign off in `.gitlab/CODEOWNERS` under
   `[Science] @you @colleague`.
2. Set a masked, read-only `SCIENCE_GATE_TOKEN` with `read_api` access in
   trusted jobs only. Never expose it to untrusted merge requests.
3. Include the component with a pinned revision available on your instance.

```yaml
include:
  - component: $CI_SERVER_FQDN/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/science-gate@<tag>
    inputs:
      governed_paths: ["mypkg/**/*", "truth/**/*", "science-gate.toml"]
      kit_ref: <tag>
```

The manual job checks the report, owner authorship, approvals and the
`science-signoff` label. Configure GitLab to reset approvals on push.
Only GitLab service account email conventions are detected automatically.
Review other agent-assisted work explicitly. The helper reads one page of
commits and label events. Use GitLab's native approval rules as well.

The [AquaLens drought example](https://github.com/talhaabidj/aqualens/tree/main/adopters/ndvi-drought)
exercises seven reference cases and three invariants. See the [changelog](CHANGELOG.md)
for upgrade notes.
