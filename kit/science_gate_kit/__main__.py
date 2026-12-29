"""Command line interface for Science Gate Kit."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from science_gate_kit import __version__, gate, truth


def _run(args: argparse.Namespace) -> int:
    if args.command == "gate":
        return gate.main(dict(os.environ))

    config = truth.Config.load(args.config)
    original = sys.path.copy()
    sys.path.insert(0, str(config.root))
    try:
        if args.command == "baseline":
            approved = truth.baseline(config)
            print(f"wrote {len(approved['cases'])} cases for review -> {config.expectations}")
            return 0
        code, report = truth.check(config)
    finally:
        sys.path[:] = original

    text = truth.markdown(report)
    truth.write_atomic(args.report_dir / "summary.md", text)
    truth.write_atomic(args.report_dir / "report.json", json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(text)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="science-gate")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("command", choices=["check", "baseline", "gate"])
    parser.add_argument("--config", type=Path, default=Path("science-gate.toml"))
    parser.add_argument("--report-dir", type=Path, default=Path("reports/science-gate"))
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except Exception as exc:
        # Scorers are user code. Never leave a successful report after a failed check.
        print(f"Science gate could not run: {exc}", file=sys.stderr)
        if args.command == "check":
            try:
                error = {"summary": {"status": "error", "exit_code": 1}, "cases": {}}
                truth.write_atomic(args.report_dir / "report.json", json.dumps(error) + "\n")
                truth.write_atomic(args.report_dir / "summary.md", "Science gate failed. See stderr.\n")
            except OSError as write_error:
                print(f"Cannot write failure report: {write_error}", file=sys.stderr)
        return truth.EXIT_BROKEN


if __name__ == "__main__":
    sys.exit(main())
