"""deploy/gcp/restatement_summary.py: the artifact the Outcome Reporter quotes after a deploy."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy" / "gcp"))
import restatement_summary as rs  # noqa: E402

URL = "https://gitlab.com/g/aqualens/-/releases/"


def _row(sid, old, new, ol, nl, tag="v1.1.0"):
    return {"session_id": sid, "from_version": "1.0.0", "to_version": "1.1.0", "old_score": old,
            "new_score": new, "old_level": ol, "new_level": nl, "release_url": URL + tag}  # fmt: skip


def test_summary_counts_this_release_and_level_changes_biggest_first():
    rows = [
        _row("a" * 36, 0.35, 0.16, "medium", "low"),
        _row("b" * 36, 0.30, 0.29, "low", "low"),
        _row("c" * 36, 0.40, 0.10, "medium", "low", tag="v1.0.9"),  # another release
    ]
    text = rs.markdown(rows, "v1.1.0")
    assert "2 past public assessments" in text and "1 changed risk level: medium -> low (1)" in text
    table = [line for line in text.splitlines() if line.startswith("| `")]
    assert table[0].startswith("| `aaaaaaaa`") and "35 -> 16" in table[0] and len(table) == 2


def test_summary_without_restatements_says_so():
    assert "0 past public assessments" in rs.markdown([], "v1.1.0")
