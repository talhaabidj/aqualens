"""``python -m science_gate_kit check | baseline | gate`` (see kit/README.md)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from science_gate_kit import gate, truth


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m science_gate_kit")
    parser.add_argument("command", choices=["check", "baseline", "gate"])
    parser.add_argument("--config", type=Path, default=Path("science-gate.toml"))
    parser.add_argument("--report-dir", type=Path, default=Path("reports/science-gate"))
    args = parser.parse_args(argv)

    if args.command == "gate":
        try:
            return gate.main(dict(os.environ))
        except gate.GateError as exc:
            print(f"Science gate could not run: {exc}", file=sys.stderr)
            return 1

    config = truth.Config.load(args.config)
    sys.path.insert(0, str(config.root))  # the adopter's scorer and invariants
    if args.command == "baseline":
        approved = truth.baseline(config)
        print(f"approved {len(approved['cases'])} cases -> {config.expectations}")
        return 0
    code, report = truth.check(config)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    text = truth.markdown(report)
    (args.report_dir / "summary.md").write_text(text)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
