"""notebooks/science_reproduced.ipynb still runs: its code cells are executed in order, offline."""

from __future__ import annotations

import json
import os
from pathlib import Path

import matplotlib

NOTEBOOK = Path(__file__).resolve().parents[2] / "notebooks" / "science_reproduced.ipynb"


def test_the_reproduction_notebook_runs(monkeypatch):
    matplotlib.use("Agg")
    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    cells = json.loads(NOTEBOOK.read_text())["cells"]
    namespace: dict = {}
    for cell in (c for c in cells if c["cell_type"] == "code"):
        source = "".join(cell["source"])
        code = "\n".join(line for line in source.splitlines() if not line.startswith("%"))
        exec(compile(code, str(NOTEBOOK), "exec"), namespace)  # our own notebook
    os.chdir(Path(__file__).resolve().parents[1])
    assert namespace["noaa_summary"]["overall"]["n"] == len(namespace["noaa_matchups"])
    assert namespace["g"]["overall"]["n"] == len(namespace["g_matchups"])
