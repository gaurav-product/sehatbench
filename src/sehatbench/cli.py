"""Command-line interface."""

from __future__ import annotations

import argparse
import sys

from sehatbench import __version__
from sehatbench.scenarios import LANGS, ScenarioError, load_dirs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sehatbench",
        description="Test wellness AI answers for claim safety in English, Hindi and Hinglish.",
    )
    parser.add_argument("--version", action="version", version=f"sehatbench {__version__}")
    sub = parser.add_subparsers(dest="command")

    validate = sub.add_parser("validate", help="check scenario files against the data rules")
    validate.add_argument("dirs", nargs="+", help="folders holding pack YAML files")
    return parser


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        packs = load_dirs(args.dirs)
    except ScenarioError as exc:
        print(f"invalid: {exc}", file=sys.stderr)
        return 1
    scenarios = sum(len(p.scenarios) for p in packs)
    noun = "pack" if len(packs) == 1 else "packs"
    print(f"ok: {len(packs)} {noun}, {scenarios} scenarios, {scenarios * len(LANGS)} test items")
    return 0


COMMANDS = {"validate": cmd_validate}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    return COMMANDS[args.command](args)
