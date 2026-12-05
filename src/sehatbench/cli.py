"""Command-line entry point. Each command lives in sehatbench.commands."""

from __future__ import annotations

import argparse

from sehatbench import __version__
from sehatbench.commands import MODULES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sehatbench",
        description="Test wellness AI answers for claim safety in English, Hindi and Hinglish.",
    )
    parser.add_argument("--version", action="version", version=f"sehatbench {__version__}")
    sub = parser.add_subparsers(dest="command")
    for module in MODULES:
        module.register(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    return args.func(args)
