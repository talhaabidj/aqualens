"""Tests for .gitlab-ci.yml itself: rules that keep pipelines from failing for reasons other than code."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

CI_FILE = Path(__file__).resolve().parents[1] / ".gitlab-ci.yml"


class _Loader(yaml.SafeLoader):
    """Keeps `!reference [job, key]` as a plain list."""


_Loader.add_constructor("!reference", lambda loader, node: loader.construct_sequence(node))


def _jobs() -> dict[str, Any]:
    return list(yaml.load_all(CI_FILE.read_text(), Loader=_Loader))[-1]


def _resolved(jobs: dict[str, Any], name: str) -> dict[str, Any]:
    job = jobs.get(name) or {}
    merged: dict[str, Any] = {}
    parents = job.get("extends", [])
    for parent in [parents] if isinstance(parents, str) else parents:
        merged.update(_resolved(jobs, parent))
    merged.update(job)
    return merged


def test_jobs_on_the_branch_ci_image_wait_for_it_to_be_built():
    """A job that switches to the branch-tagged CI image must need ci-image, or it can start first.

    Seen on MR 62: pip-audit pulled `ci/python:<branch>` before ci-image had pushed it.
    """
    jobs = _jobs()
    late = []
    for name, job in jobs.items():
        if not isinstance(job, dict) or name.startswith("."):
            continue
        resolved = _resolved(jobs, name)
        uses_branch_image = "CI_PY_IMAGE" in str(resolved.get("image", "")) and (
            "CI_COMMIT_REF_SLUG" in str(resolved.get("rules", ""))
        )
        if uses_branch_image and "ci-image" not in str(resolved.get("needs", "")):
            late.append(name)
    assert late == []
