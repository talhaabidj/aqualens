"""OSI licence gate for every third-party component (hackathon Official Rules §4).

Reads licence lists written by the CI jobs from their installed dependencies:

- Python: ``ci/licences_python.py`` output (list of {name, version, license, source});
- npm: ``pnpm licenses list --prod --json`` output ({license: [{name, versions, ...}]}).

Each licence string is normalised to SPDX identifiers. An ``A OR B`` choice passes when any option
is OSI-approved; ``A AND B`` needs all of them. Anything else must be listed, with a reason, in the
exceptions file, which is reviewed like code. Missing input files are skipped (a merge request
pipeline may run only one of the jobs). Writes a Markdown report and exits 1 on any failure.

Time complexity O(D) for D dependencies.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# OSI-approved licences we encounter, by SPDX id (opensource.org/licenses).
OSI = {
    "0BSD", "Apache-2.0", "BSD-1-Clause", "BSD-2-Clause", "BSD-3-Clause", "BlueOak-1.0.0",
    "EPL-2.0", "GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later", "HPND",
    "ISC", "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later", "MIT",
    "MIT-0", "MIT-CMU", "MPL-1.1", "MPL-2.0", "OFL-1.1", "PSF-2.0", "Python-2.0", "Unlicense",
    "Zlib",
}  # fmt: skip

# Names used by Trove classifiers and older package metadata, mapped to SPDX ids.
ALIASES = {
    "apache software license": "Apache-2.0",
    "apache 2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "mit license": "MIT",
    "bsd license": "BSD-3-Clause",
    "3-clause bsd license": "BSD-3-Clause",  # protobuf's metadata
    "bsd": "BSD-3-Clause",
    "isc license (iscl)": "ISC",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
    "mozilla public license 1.1 (mpl 1.1)": "MPL-1.1",
    "gnu lesser general public license v3 (lgplv3)": "LGPL-3.0-only",
    "gnu lesser general public license v2 or later (lgplv2+)": "LGPL-2.1-or-later",
    "gnu general public license v2 or later (gplv2+)": "GPL-2.0-or-later",
    "python software foundation license": "PSF-2.0",
    "cmu license (mit-cmu)": "MIT-CMU",
    "sil open font license": "OFL-1.1",
    "sil open font license 1.1 (ofl-1.1)": "OFL-1.1",
    "the unlicense (unlicense)": "Unlicense",
}


@dataclass(frozen=True, slots=True)
class Component:
    ecosystem: str
    name: str
    version: str
    license: str


def _unwrap(text: str) -> str:
    """Drop one pair of parentheses only when it wraps the whole text: "(MIT OR X)" -> "MIT OR X",
    but "Mozilla Public License 2.0 (MPL 2.0)" is left alone."""
    text = text.strip()
    if text.startswith("(") and text.endswith(")") and text.count("(") == 1:
        return text[1:-1].strip()
    return text


def spdx(term: str) -> str:
    term = _unwrap(term)
    return ALIASES.get(term.lower(), term)


def normalise(expression: str) -> str:
    """The expression with every licence name replaced by its SPDX id."""
    parts = re.split(r"(\s+(?:OR|AND)\s+)", _unwrap(expression))
    return "".join(p if p.strip() in {"OR", "AND"} else spdx(p) for p in parts)


def is_osi(expression: str) -> bool:
    """True when the licence expression is satisfiable with OSI-approved licences only."""
    expression = expression.strip()
    if not expression:
        return False
    alternatives = re.split(r"\s+OR\s+", _unwrap(expression))
    return any(
        all(spdx(part) in OSI for part in re.split(r"\s+AND\s+", _unwrap(alt)))
        for alt in alternatives
    )


def read_python(path: Path) -> list[Component]:
    rows = json.loads(path.read_text())
    return [Component("python", r["name"], r["version"], r["license"]) for r in rows]


def read_npm(path: Path) -> list[Component]:
    data = json.loads(path.read_text())
    return [
        Component("npm", pkg["name"], ",".join(pkg.get("versions", [])), license_)
        for license_, pkgs in data.items()
        for pkg in pkgs
    ]


def load(paths: list[Path]) -> list[Component]:
    components: list[Component] = []
    for path in paths:
        if not path.exists():
            continue
        components += (
            read_npm(path) if isinstance(json.loads(path.read_text()), dict) else read_python(path)
        )
    return components


def check(components: list[Component], exceptions: dict[str, dict[str, str]]) -> tuple[list, list]:
    """(failures, exceptions used). An exception names ecosystem:package and states why."""
    failures, used = [], []
    for c in components:
        if is_osi(c.license):
            continue
        key = f"{c.ecosystem}:{c.name}"
        if key in exceptions:
            used.append((c, exceptions[key]["reason"]))
        else:
            failures.append(c)
    return failures, used


def report(components: list[Component], failures: list, used: list) -> str:
    counts = Counter(normalise(c.license) for c in components)
    lines = [
        "### Licence gate (OSI-approved licences)",
        "",
        f"{len(components)} third-party components checked "
        f"({sum(c.ecosystem == 'python' for c in components)} Python, "
        f"{sum(c.ecosystem == 'npm' for c in components)} npm): "
        + ("**pass**." if not failures else f"**{len(failures)} not OSI-approved**."),
        "",
        "| Licence | Components |",
        "|---|---|",
        *[f"| {lic} | {n} |" for lic, n in counts.most_common()],
    ]
    if used:
        lines += ["", "Reviewed exceptions:", ""]
        lines += [f"- `{c.ecosystem}:{c.name}` ({c.license}): {reason}" for c, reason in used]
    if failures:
        lines += ["", "Not OSI-approved and not excepted:", ""]
        lines += [f"- `{c.ecosystem}:{c.name}` {c.version}: {c.license}" for c in failures]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--exceptions", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("reports/licences.md"))
    args = parser.parse_args(argv)

    exceptions = tomllib.loads(args.exceptions.read_text()).get("exception", {})
    if missing := [str(p) for p in args.inputs if not p.exists()]:
        # A gate that checked nothing must not pass: the jobs that list the licences did not run.
        print(f"licence lists missing: {', '.join(missing)}", file=sys.stderr)
        return 2
    components = load(args.inputs)
    failures, used = check(components, exceptions)
    text = report(components, failures, used)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text)
    print(text)
    return 1 if failures else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
