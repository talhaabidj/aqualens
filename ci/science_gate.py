"""Science change control (AGENTS.md rule 2): a person approves every change to the science.

Runs in merge request pipelines whose changes touch the governed science (reference scenes,
expectations, known violations, indices, risk model, satellite provider). It passes only when the
merge request is approved, read from GitLab's predefined CI_MERGE_REQUEST_APPROVED. Agents can open
such merge requests but cannot approve them, so the science never changes without a human.
"""

from __future__ import annotations

import os
import sys

MESSAGE = """\
This merge request changes the governed science (see AGENTS.md).
It needs a person's approval before it can pass:
  1. read the Earth Truth before/after table in the merge request;
  2. approve the merge request;
  3. re-run this job (science-gate).
"""


def approved(env: dict[str, str]) -> bool:
    return env.get("CI_MERGE_REQUEST_APPROVED", "").lower() == "true"


def main(env: dict[str, str] | None = None) -> int:
    env = dict(os.environ) if env is None else env
    if approved(env):
        print(f"Science change approved (merge request !{env.get('CI_MERGE_REQUEST_IID', '?')}).")
        return 0
    print(MESSAGE, file=sys.stderr)
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
