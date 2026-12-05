"""sehatbench leaderboard: one comparison table across runs."""

from __future__ import annotations

import argparse
import json
import sys

from sehatbench.leaderboard import collect, render_markdown


def register(sub) -> None:
    p = sub.add_parser("leaderboard", help="compare several runs in one table")
    p.add_argument("runs", nargs="+", help="run folders, e.g. runs/*")
    p.add_argument("--out", default="leaderboard.md", help="Markdown file to write")
    p.set_defaults(func=cmd)


def cmd(args: argparse.Namespace) -> int:
    try:
        entries = collect(args.runs)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"could not read a run folder: {exc}", file=sys.stderr)
        return 2
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(render_markdown(entries))
    print(f"Wrote {len(entries)} runs to {args.out}")
    return 0
