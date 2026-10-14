"""Which release does this push approve? Prints dotenv lines for the release jobs.

A release is approved by merging a Release Scribe merge request, which adds exactly one
``release-notes/v<semver>.md``. This finds that file among the files added between two commits and
prints RELEASE_VERSION, RELEASE_TAG and RELEASE_NOTES. Exits 1 when there is not exactly one.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

NOTES = re.compile(r"^release-notes/v(\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?)\.md$")


def added_files(before: str, after: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=A", before, after],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def release_from(paths: list[str]) -> tuple[str, str]:
    """(version, notes path) for the single release-notes file added, else ValueError."""
    found = [(m.group(1), p) for p in paths if (m := NOTES.match(p))]
    if len(found) != 1:
        raise ValueError(
            f"expected one new release-notes/v<semver>.md, found {len(found)}: {found}"
        )
    return found[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args(argv)
    try:
        version, notes = release_from(added_files(args.before, args.after))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"RELEASE_VERSION={version}\nRELEASE_TAG=v{version}\nRELEASE_NOTES={notes}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
