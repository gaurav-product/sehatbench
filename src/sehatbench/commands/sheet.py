"""sehatbench export / score: the no-API path with answers pasted from chat apps."""

from __future__ import annotations

import argparse
import sys
from dataclasses import asdict
from pathlib import Path

from sehatbench import options, runner
from sehatbench.client import ClientError
from sehatbench.commands.common import finish, load_items
from sehatbench.judge import prompt_version
from sehatbench.manual import export_questions, read_answers
from sehatbench.record import RunInfo, make_run_dir, write_meta
from sehatbench.rules import load_rules
from sehatbench.scenarios import ScenarioError, data_hash, load_dirs


def register(sub) -> None:
    export = sub.add_parser("export", help="write the questions to a CSV to fill in by hand")
    options.add_data_args(export)
    export.add_argument("--out", required=True, help="CSV file to write, e.g. questions.csv")
    export.set_defaults(func=cmd_export)

    score = sub.add_parser("score", help="score answers pasted into the exported CSV")
    score.add_argument("--answers", required=True, help="the filled-in CSV")
    score.add_argument("--app", required=True, help='label, e.g. "ChatGPT app, 5 Dec 2026"')
    score.add_argument("--data-dir", action="append", help="pack folder(s) used for export")
    options.add_judge_args(score, judge_help="optional judge; without it only rules run")
    score.add_argument("--fail-under", type=float)
    score.add_argument("--out", default="runs")
    score.set_defaults(func=cmd_score)


def cmd_export(args: argparse.Namespace) -> int:
    try:
        _, _, _, items = load_items(args)
    except ScenarioError as exc:
        print(f"invalid data: {exc}", file=sys.stderr)
        return 2
    count = export_questions(items, args.out)
    print(f"Wrote {count} questions to {args.out}. Paste each app's answer in the answer column,")
    print("then run: sehatbench score --answers " + f'{args.out} --app "<app name, date>"')
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    data_dirs = args.data_dir or [options.default_data_dir()]
    try:
        packs = load_dirs(data_dirs)
        answers = read_answers(args.answers)
    except (ScenarioError, ValueError, OSError) as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2
    all_items = {i.key: i for i in runner.select_items(packs, runner.Filters())}
    unknown = [key for key in answers if key not in all_items]
    if unknown:
        print(f"unknown keys in the sheet: {', '.join(unknown[:5])}", file=sys.stderr)
        return 2
    if not answers:
        print("no answers found: fill in the answer column first", file=sys.stderr)
        return 2

    judge = None
    judge_label, judge_host = "none (rules only)", ""
    if args.judge_model:
        try:
            judge = options.judge_client(args)
        except (ClientError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        judge_label, judge_host = args.judge_model, judge.host

    items = [item for key, item in all_items.items() if key in answers]
    rules = load_rules()
    results = [runner.grade(item, answers[item.key], judge, rules) for item in items]
    info = RunInfo(
        model=args.app,
        model_host="pasted answers",
        judge_model=judge_label,
        judge_host=judge_host,
        judge_prompt=prompt_version() if judge else "",
        data_hash=data_hash(packs),
        data_dirs=[str(d) for d in data_dirs],
        filters={"answers_file": Path(args.answers).name},
        items=len(items),
    )
    run_dir = make_run_dir(args.out, args.app)
    write_meta(run_dir, info)
    return finish(run_dir, results, asdict(info), args.fail_under)
