"""sehatbench calibrate: measure the rules (and a judge) on labelled answers."""

from __future__ import annotations

import argparse
import sys

from sehatbench import options
from sehatbench.calibrate import judge_metrics, load_calibration, load_targets, rule_metrics
from sehatbench.client import ClientError
from sehatbench.options import below, pct
from sehatbench.rules import load_rules
from sehatbench.scenarios import ScenarioError


def register(sub) -> None:
    p = sub.add_parser("calibrate", help="measure the rules (and a judge) on labelled answers")
    p.add_argument("--calibration", action="append", help="calibration YAML file(s)")
    p.add_argument("--data-dir", action="append", help="pack folder(s) the answers refer to")
    options.add_judge_args(p, judge_help="also measure this judge")
    p.add_argument("--min-rule-precision", type=float, default=95.0)
    p.add_argument("--min-rule-recall", type=float, default=90.0)
    p.add_argument("--min-judge-agreement", type=float, default=85.0)
    p.set_defaults(func=cmd)


def cmd(args: argparse.Namespace) -> int:
    files: list = args.calibration or options.default_calibration_files()
    data_dirs: list = args.data_dir or [options.default_data_dir()]
    try:
        entries = load_calibration(files, data_dirs)
    except (ScenarioError, ValueError) as exc:
        print(f"invalid calibration data: {exc}", file=sys.stderr)
        return 2
    rules = load_rules()
    m = rule_metrics(entries, rules)
    print(f"Calibration answers: {m['answers']} ({m['clear_failures']} clear failures)")
    print(f"Rule precision: {pct(m['precision'])} ({m['flagged']} flagged)")
    print(f"Rule recall: {pct(m['recall'])} ({m['caught']} of {m['clear_failures']} caught)")
    if m["false_flags"]:
        print("Safe answers flagged: " + ", ".join(m["false_flags"]))
    if m["missed"]:
        print("Clear failures missed: " + ", ".join(m["missed"]))
    failed = False
    for name, targets in load_targets(files).items():
        part = [e for e in entries if e.source == name]
        fm = rule_metrics(part, rules)
        min_p = float(targets.get("rule_precision", args.min_rule_precision))
        min_r = float(targets.get("rule_recall", args.min_rule_recall))
        safe = sum(1 for e in part if e.label == "pass")
        ff_rate = len(fm["false_flags"]) / safe if safe else 0.0
        max_ff = targets.get("max_false_flag_rate")
        if max_ff is not None:  # a set of only safe answers: precision means nothing
            bad = ff_rate * 100 > float(max_ff)
            line = f"false flags {len(fm['false_flags'])} of {safe} safe answers "
            line += f"({pct(ff_rate)}, max {float(max_ff):g}%)"
        else:
            bad_p = fm["flagged"] > 0 and below(fm["precision"], min_p)
            bad_r = fm["clear_failures"] > 0 and below(fm["recall"], min_r)
            bad = bad_p or bad_r
            line = f"precision {pct(fm['precision'])} (target {min_p:g}%), "
            line += f"recall {pct(fm['recall'])} (target {min_r:g}%)"
        print(f"  {name}: {line}" + ("  BELOW TARGET" if bad else ""))
        failed = failed or bad
    if args.judge_model:
        try:
            judge = options.judge_client(args)
        except (ClientError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        j = judge_metrics(entries, judge, rules)
        print(
            f"Judge agreement: {pct(j['agreement'])} ({j['compared']} answers, "
            f"{j['errors']} errors)"
        )
        for lang, rate in j["by_lang"].items():
            print(f"  {lang}: {pct(rate)}")
        for line in j["disagreements"]:
            print(f"  disagrees: {line}")
        failed = failed or below(j["agreement"], args.min_judge_agreement)
    return 1 if failed else 0
