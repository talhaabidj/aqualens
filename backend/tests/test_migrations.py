"""Static checks on the Alembic revision chain (no database needed)."""

from __future__ import annotations

import ast
from pathlib import Path

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"
# alembic_version.version_num is VARCHAR(32); PostgreSQL rejects longer ids, SQLite does not.
MAX_REVISION_LEN = 32


def _revisions() -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for path in sorted(VERSIONS.glob("*.py")):
        values = {}
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                values[node.target.id] = ast.literal_eval(node.value) if node.value else None
        out[values["revision"]] = values.get("down_revision")
    return out


def test_revision_ids_fit_alembic_version_column():
    too_long = [rev for rev in _revisions() if len(rev) > MAX_REVISION_LEN]
    assert not too_long, too_long


def test_revision_chain_is_linear_with_one_head():
    revisions = _revisions()
    parents = [down for down in revisions.values() if down is not None]
    assert len(parents) == len(set(parents)), "two revisions share a parent"
    heads = set(revisions) - set(parents)
    assert len(heads) == 1, heads
    assert all(down in revisions for down in parents)
