"""List the licence of every installed Python distribution, as JSON, for ci/licence_gate.py.

Sources in order of precision: the SPDX ``License-Expression`` field (PEP 639), then
``License :: OSI Approved :: …`` classifiers, then the free-text ``License`` field when it is short
(long values are a pasted licence text, reported as such). Standard library only.
"""

from __future__ import annotations

import json
import sys
from importlib import metadata

_CLASSIFIER = "License :: OSI Approved :: "


def describe(dist: metadata.Distribution) -> dict[str, str]:
    meta = dist.metadata
    name, version = meta.get("Name", "?"), meta.get("Version", "?")
    if expr := (meta.get("License-Expression") or "").strip():
        return {"name": name, "version": version, "license": expr, "source": "expression"}
    osi = [
        c[len(_CLASSIFIER) :] for c in meta.get_all("Classifier") or [] if c.startswith(_CLASSIFIER)
    ]
    if osi:
        return {
            "name": name,
            "version": version,
            "license": " OR ".join(osi),
            "source": "classifier",
        }
    text = (meta.get("License") or "").strip()
    if text and len(text) <= 80 and "\n" not in text:
        return {"name": name, "version": version, "license": text, "source": "license-field"}
    return {
        "name": name,
        "version": version,
        "license": "LICENSE-TEXT" if text else "UNKNOWN",
        "source": "license-text" if text else "none",
    }


def main() -> int:
    seen: dict[str, dict[str, str]] = {}
    for dist in metadata.distributions():
        row = describe(dist)
        seen.setdefault(row["name"].lower(), row)
    json.dump(sorted(seen.values(), key=lambda r: r["name"].lower()), sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
