"""requirements.txt (production images) and pyproject.toml (CI image) must pin the same versions.

They drifted once: a security upgrade changed one file, and the CI image kept the vulnerable pins.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _pins(lines: list[str]) -> dict[str, str]:
    out = {}
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if "==" in line:
            name, version = line.split("==", 1)
            out[name.split("[", 1)[0].strip().lower()] = version.strip()
    return out


def test_requirements_and_pyproject_pin_the_same_versions():
    requirements = _pins((BACKEND / "requirements.txt").read_text().splitlines())
    pyproject = _pins(
        tomllib.loads((BACKEND / "pyproject.toml").read_text())["project"]["dependencies"]
    )
    assert requirements == pyproject
