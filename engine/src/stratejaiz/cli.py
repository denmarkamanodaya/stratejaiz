"""Command-line entry point and composition root: `stratejaiz build|train|eval|serve|demo`.

Commands are skeletons in P0; each phase fills one in (STATUS.md).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from stratejaiz.config import Config, load_config

COMMANDS: dict[str, str] = {
    "build": "data repo -> var/bronze -> var/silver -> var/gold (P1-P4)",
    "train": "var/gold -> var/models (P5)",
    "eval": "metrics -> docs/eval/ (P10)",
    "serve": "FastAPI on :8000 (P7)",
    "demo": "build -> train -> serve (P7)",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stratejaiz", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in COMMANDS.items():
        sub.add_parser(name, help=help_text)
    return parser


def _ensure_var(config: Config) -> None:
    """Create the git-ignored output directory. Derived data only ever goes here."""
    config.var_dir.mkdir(parents=True, exist_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, build config once, and run one command. Returns the exit code."""
    args = _parser().parse_args(argv)
    config = load_config()
    _ensure_var(config)
    print(f"stratejaiz {args.command}: not implemented yet ({COMMANDS[args.command]})")
    return 2


if __name__ == "__main__":
    sys.exit(main())
