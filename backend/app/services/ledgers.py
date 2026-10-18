"""Approval ledgers bundled with the build (``backend/ledgers/v<version>.json``).

A ledger lists every decision a person made and every step an agent took for one release, each
entry with the GitLab API path it was read from and a SHA-256 chained to the one before
(``ci/approval_ledger.py`` builds and verifies them against GitLab). The API serves them on the
public ``/verified`` page and re-checks each chain when it loads the file, so a ledger edited by
hand shows as broken. O(total entries), once per process.
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

LEDGER_DIR = Path(__file__).resolve().parents[2] / "ledgers"
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
SUMMARY_KEYS = ("version", "tag", "built_at", "head", "ok", "counts", "rules")


def _digest(data: Any) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def chain_intact(doc: dict[str, Any]) -> bool:
    """Every entry's hash matches its content and the chain ends at the recorded head."""
    head = hashlib.sha256(f"aqualens-approval-ledger:{doc['version']}".encode()).hexdigest()
    for entry in doc["entries"]:
        content = {k: v for k, v in entry.items() if k not in ("sha256", "chain")}
        if _digest(content) != entry["sha256"]:
            return False
        head = hashlib.sha256((head + entry["sha256"]).encode()).hexdigest()
        if head != entry["chain"]:
            return False
    return head == doc["head"]


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


@lru_cache(maxsize=1)
def _load() -> dict[str, dict[str, Any]]:
    ledgers: dict[str, dict[str, Any]] = {}
    for path in LEDGER_DIR.glob("v*.json"):
        doc = json.loads(path.read_text())
        if VERSION.match(doc.get("version", "")):
            ledgers[doc["version"]] = {**doc, "chain_intact": chain_intact(doc)}
    return ledgers


def summaries() -> list[dict[str, Any]]:
    """One line per release, newest first: counts, rules, head, whether the chain is intact."""
    docs = sorted(_load().values(), key=lambda d: _key(d["version"]), reverse=True)
    return [
        {
            **{k: d[k] for k in SUMMARY_KEYS},
            "commit": d["window"]["commit"],
            "previous_tag": d["window"]["previous_tag"] or None,
            "chain_intact": d["chain_intact"],
        }
        for d in docs
    ]


def ledger(version: str) -> dict[str, Any] | None:
    """The full ledger of one release (``1.1.0`` or its tag ``v1.1.0``), or None."""
    version = version.removeprefix("v")
    if not VERSION.match(version):
        return None
    return _load().get(version)
