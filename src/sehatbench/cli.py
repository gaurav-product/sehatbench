"""Command-line interface."""

from __future__ import annotations

import argparse

from sehatbench import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sehatbench",
        description="Test wellness AI answers for claim safety in English, Hindi and Hinglish.",
    )
    parser.add_argument("--version", action="version", version=f"sehatbench {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
