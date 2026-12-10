"""Which release does this push approve? Prints dotenv lines for the release jobs.

A release is approved by merging the merge request that writes its notes,
``release-notes/v<semver>.md``: either a Release Scribe merge request that adds the file, or a later
one that finishes notes already on the default branch for a version not tagged yet. This finds that
one file among the files changed between two commits and prints RELEASE_VERSION, RELEASE_TAG and
RELEASE_NOTES. Exits 1 when there is not exactly one, including when the notes of a version that is
already tagged change: a published release's notes are frozen with its evidence bundle.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

NOTES = re.compile(r"^release-notes/v(\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?)\.md$")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def changed_files(before: str, after: str) -> list[tuple[str, str]]:
    """(status letter, path) for each file changed between the commits; renames count as added."""
    out = _git("diff", "--name-status", "--no-renames", before, after)
    return [(line[0], line.split("\t", 1)[1]) for line in out.splitlines() if line]


def released_tags(remote: str = "origin") -> set[str]:
    """Tags that exist on the remote: the shallow clone a job starts from may lack them locally."""
    out = _git("ls-remote", "--tags", "--refs", remote)
    return {line.rsplit("refs/tags/", 1)[1] for line in out.splitlines() if "refs/tags/" in line}


def release_from(changes: list[tuple[str, str]], released: set[str]) -> tuple[str, str]:
    """(version, notes path) this change approves, else ValueError.

    Added notes win; otherwise modified notes count only for a version that has no tag yet.
    """
    notes = [(status, m.group(1), path) for status, path in changes if (m := NOTES.match(path))]
    found = [(v, p) for s, v, p in notes if s == "A"]
    if not found:
        found = [(v, p) for s, v, p in notes if s == "M" and f"v{v}" not in released]
    if len(found) != 1:
        frozen = sorted(f"v{v}" for s, v, _ in notes if s == "M" and f"v{v}" in released)
        hint = f"; released notes are frozen: {', '.join(frozen)}" if frozen else ""
        raise ValueError(
            f"expected one new or unreleased release-notes/v<semver>.md, found {len(found)}: "
            f"{found}{hint}"
        )
    return found[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args(argv)
    try:
        version, notes = release_from(changed_files(args.before, args.after), released_tags())
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"RELEASE_VERSION={version}\nRELEASE_TAG=v{version}\nRELEASE_NOTES={notes}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
