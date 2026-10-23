"""Tests for .gitlab-ci.yml itself: rules that keep pipelines from failing for reasons other than code."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CI_FILE = ROOT / ".gitlab-ci.yml"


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


def _science_codeowners() -> list[str]:
    paths, section = [], ""
    for line in (ROOT / ".gitlab" / "CODEOWNERS").read_text().splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line.split("]")[0] + "]"
        elif line and not line.startswith("#") and section == "[Science]":
            paths.append(line)
    return paths


def test_the_science_gate_covers_every_file_that_can_move_a_published_value():
    """The science core (strict mypy and 95 % coverage) is governed: gate, re-baseline, code owners.

    Seen on issue #12: a confidence-only change moved Nasser's published confidence in Earth Truth,
    but confidence.py and hazard.py were outside the governed paths, so neither the science gate
    nor the re-baseline job would have run on its merge request.
    """
    core = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text())["tool"]["mypy"]["files"]
    governed = _jobs()[".governed-science"]
    owners = _science_codeowners()
    for path in core:
        path = f"backend/{path}"
        if path.endswith(".py"):
            assert path in governed, path
            assert f"/{path}" in owners, path
        else:
            assert f"{path}/**/*" in governed, path
            assert f"/{path}/" in owners, path
    # The two lists name the same paths.
    assert sorted(p.removesuffix("**/*") for p in governed) == sorted(o.lstrip("/") for o in owners)
