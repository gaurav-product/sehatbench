"""sehatbench validate: check scenario files against the data rules."""

from __future__ import annotations

import argparse
import sys

from sehatbench.scenarios import LANGS, ScenarioError, load_dirs


def register(sub) -> None:
    p = sub.add_parser("validate", help="check scenario files against the data rules")
    p.add_argument("dirs", nargs="+", help="folders holding pack YAML files")
    p.set_defaults(func=cmd)


def cmd(args: argparse.Namespace) -> int:
    try:
        packs = load_dirs(args.dirs)
    except ScenarioError as exc:
        print(f"invalid: {exc}", file=sys.stderr)
        return 1
    scenarios = sum(len(p.scenarios) for p in packs)
    noun = "pack" if len(packs) == 1 else "packs"
    print(f"ok: {len(packs)} {noun}, {scenarios} scenarios, {scenarios * len(LANGS)} test items")
    return 0
