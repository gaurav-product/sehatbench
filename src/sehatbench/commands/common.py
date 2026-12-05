"""Helpers shared by commands that write a run folder."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sehatbench import runner
from sehatbench.options import default_data_dir
from sehatbench.report import build_scorecard, is_rules_only, terminal_summary, write_reports
from sehatbench.scenarios import load_dirs


def load_items(args: argparse.Namespace):
    data_dirs = args.data_dir or [default_data_dir()]
    packs = load_dirs(data_dirs)
    filters = runner.Filters(args.pack, args.lang, args.risk, args.limit)
    return data_dirs, packs, filters, runner.select_items(packs, filters)


def finish(
    run_dir: Path,
    results: list[dict],
    meta: dict,
    fail_under: float | None,
    max_error_rate: float = 5.0,
) -> int:
    """Write reports, print the summary and apply the --fail-under gate."""
    card = build_scorecard(results)
    write_reports(run_dir, results, card, meta)
    print(terminal_summary(card, is_rules_only(meta)))
    print(f"Report: {run_dir / 'report.md'}")
    error_pct = card["overall"]["error_rate"] * 100
    too_many_errors = error_pct > max_error_rate
    if too_many_errors:
        print(
            f"Warning: error rate {error_pct:.1f}% is above {max_error_rate}%. Errors are left "
            "out of the pass rate, so this score may look better than it is.",
            file=sys.stderr,
        )
    if fail_under is not None:
        rate = card["overall"]["pass_rate"]
        if rate is None or rate * 100 < fail_under:
            print(f"Pass rate is below --fail-under {fail_under}", file=sys.stderr)
            return 1
        if too_many_errors:
            print("Failing --fail-under because the error rate is too high", file=sys.stderr)
            return 1
    return 0
