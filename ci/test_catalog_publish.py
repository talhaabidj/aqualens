"""Tests for ci/catalog_publish.py (offline; GraphQL faked)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_publish as cp  # noqa: E402

FLOW = """name: "Test Flow"
description: "d"
public: true
definition:
  version: v1
  environment: ambient
  components: []
  routers: []
  flow: {entry_point: x}
"""


def _flows(tmp_path: Path) -> Path:
    d = tmp_path / "flows"
    d.mkdir()
    (d / "a.yml").write_text(FLOW)
    return d


def test_plan_create_update_unchanged(tmp_path):
    d = _flows(tmp_path)
    assert cp.plan(d, {"flows": {}}) == [("create", d / "a.yml")]
    mapping = {
        "flows": {"flows/a.yml": {"latest_sync": {"definition_hash": cp.file_hash(d / "a.yml")}}}
    }
    assert cp.plan(d, mapping)[0][0] == "unchanged"
    (d / "a.yml").write_text(FLOW.replace('"d"', '"changed"'))
    assert cp.plan(d, mapping)[0][0] == "update"


def test_publish_create_records_component_compatible_mapping(tmp_path):
    d = _flows(tmp_path)
    sent = {}

    def fake(query, variables):
        sent.update(variables["input"])
        return {
            "aiCatalogFlowCreate": {
                "errors": [],
                "item": {
                    "id": "gid://gitlab/Ai::Catalog::Item/7",
                    "latestVersion": {"versionName": "1.0.0"},
                },
            }
        }

    mapping: dict = {"flows": {}}
    line = cp.publish(d / "a.yml", "create", "42", fake, mapping, "catalog-1")
    assert sent["projectId"] == "gid://gitlab/Project/42" and sent["release"] is True
    assert "version: v1" in sent["definition"]
    entry = mapping["flows"]["flows/a.yml"]
    assert entry["catalog_id"].endswith("/7") and entry["latest_sync"]["catalog_version"] == "1.0.0"
    assert entry["latest_sync"]["definition_hash"] == cp.file_hash(d / "a.yml")
    assert "create: a.yml" in line


def test_repository_flows_load():
    for path in sorted(cp.FLOWS.glob("*.yml")):
        flow = cp.load_flow(path)
        assert (
            flow["name"].startswith("AquaLens · ")
            and flow["definition"]["environment"] == "ambient"
        )
