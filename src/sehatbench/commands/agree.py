"""sehatbench agree: compare a run's results with human labels."""

from __future__ import annotations

import argparse
import sys

from sehatbench.agree import agreement, read_jsonl
from sehatbench.options import pct


def register(sub) -> None:
    p = sub.add_parser("agree", help="compare a run's results with human labels")
    p.add_argument("results", help="results.jsonl from a run")
    p.add_argument("labels", help="JSONL of human labels: key, outcome, optional lines")
    p.set_defaults(func=cmd)


def cmd(args: argparse.Namespace) -> int:
    try:
        a = agreement(read_jsonl(args.results), read_jsonl(args.labels))
    except ValueError as exc:
        print(f"invalid labels: {exc}", file=sys.stderr)
        return 2
    print(f"Item agreement: {pct(a['item_agreement'])} ({a['items_compared']} items)")
    print(f"Line agreement: {pct(a['line_agreement'])} ({a['lines_compared']} lines)")
    print(f"Skipped (errors, unjudged or unknown keys): {a['skipped']}")
    if a["review_items"]:
        print(f"Marked needs review by the tool (not compared): {a['review_items']}")
    if a["disagreements"]:
        print("Disagreements: " + ", ".join(a["disagreements"]))
    return 0
