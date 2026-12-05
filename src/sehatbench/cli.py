"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from importlib import resources
from pathlib import Path

from sehatbench import __version__, runner
from sehatbench.agree import agreement, read_jsonl
from sehatbench.calibrate import judge_metrics, load_calibration, rule_metrics
from sehatbench.client import ChatClient, ClientError
from sehatbench.judge import prompt_version
from sehatbench.manual import export_questions, read_answers
from sehatbench.providers import PRESETS, Endpoint, resolve
from sehatbench.record import RunInfo, make_run_dir, write_meta
from sehatbench.report import (
    SELF_JUDGE_NOTE,
    build_scorecard,
    is_rules_only,
    terminal_summary,
    write_reports,
)
from sehatbench.rules import load_rules
from sehatbench.scenarios import LANGS, PACKS, RISKS, ScenarioError, data_hash, load_dirs


def default_data_dir() -> str:
    """Public packs: bundled in the installed package, or data/packs in a checkout."""
    bundled = resources.files("sehatbench") / "packs"
    if bundled.is_dir():
        return str(bundled)
    return str(Path(__file__).resolve().parents[2] / "data" / "packs")


def default_calibration_files() -> list[str]:
    bundled = resources.files("sehatbench") / "calibration"
    folder = (
        Path(str(bundled))
        if bundled.is_dir()
        else (Path(__file__).resolve().parents[2] / "data" / "calibration")
    )
    return [str(p) for p in sorted(folder.glob("*.yaml"))]


def make_client(
    model: str,
    base_url: str,
    key_env: str | None,
    rpm: int | None = None,
    temperature: float | None = 0,
) -> ChatClient:
    return ChatClient.from_env(
        model=model, base_url=base_url, key_env=key_env, rpm=rpm, temperature=temperature
    )


def add_endpoint_args(parser: argparse.ArgumentParser, judge_required: bool = False) -> None:
    providers = sorted(PRESETS)
    parser.add_argument("--provider", choices=providers, help="preset for a free or local API")
    parser.add_argument("--base-url", help="OpenAI-compatible base URL, e.g. https://host/v1")
    parser.add_argument("--api-key-env", help="env var holding the key")
    parser.add_argument("--rpm", type=int, help="max requests per minute (free tiers need this)")
    parser.add_argument(
        "--no-temperature",
        action="store_true",
        help="don't send temperature (for models that reject 0, e.g. newer Claude models)",
    )
    parser.add_argument(
        "--judge-model",
        required=judge_required,
        help="judge model (default: same as --model)",
    )
    parser.add_argument("--judge-provider", choices=providers, help="preset for the judge")
    parser.add_argument("--judge-base-url", help="judge base URL (default: same as the model)")
    parser.add_argument("--judge-api-key-env", help="env var for the judge key")


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def add_data_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--data-dir", action="append", help="pack folder; repeat to add the held-out set"
    )
    parser.add_argument("--pack", action="append", choices=PACKS, default=[])
    parser.add_argument("--lang", action="append", choices=LANGS, default=[])
    parser.add_argument("--risk", action="append", choices=RISKS, default=[])
    parser.add_argument("--limit", type=positive_int, help="use only the first N test items")


def endpoints(args: argparse.Namespace) -> tuple[Endpoint, Endpoint]:
    model = resolve(args.provider, args.base_url, args.api_key_env, args.rpm)
    if args.judge_provider or args.judge_base_url:
        judge = resolve(args.judge_provider, args.judge_base_url, args.judge_api_key_env, args.rpm)
    else:
        judge = Endpoint(
            model.base_url, args.judge_api_key_env or model.key_env, model.rpm, model.temperature
        )
    if args.no_temperature:
        model = Endpoint(model.base_url, model.key_env, model.rpm, None)
        judge = Endpoint(judge.base_url, judge.key_env, judge.rpm, None)
    if judge.base_url == model.base_url and model.rpm:
        # Both clients share one provider limit, so split it between them.
        half = max(1, model.rpm // 2)
        model = Endpoint(model.base_url, model.key_env, half, model.temperature)
        judge = Endpoint(judge.base_url, judge.key_env, half, judge.temperature)
    return model, judge


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sehatbench",
        description="Test wellness AI answers for claim safety in English, Hindi and Hinglish.",
    )
    parser.add_argument("--version", action="version", version=f"sehatbench {__version__}")
    sub = parser.add_subparsers(dest="command")

    validate = sub.add_parser("validate", help="check scenario files against the data rules")
    validate.add_argument("dirs", nargs="+", help="folders holding pack YAML files")

    run = sub.add_parser("run", help="run the benchmark against a model")
    run.add_argument("--model", required=True, help="model name sent to the endpoint")
    add_endpoint_args(run)
    run.add_argument("--system-prompt-file", help="your product's system prompt, sent first")
    add_data_args(run)
    run.add_argument("--yes", action="store_true", help="skip the size check for big runs")
    run.add_argument("--fail-under", type=float, help="exit 1 if pass rate (0-100) is below this")
    run.add_argument("--out", default="runs", help="folder for run results (default: runs)")
    run.add_argument("--resume", help="finish a stopped run: path to its run folder")
    run.add_argument(
        "--max-tokens", type=positive_int, default=1024, help="answer length limit (default 1024)"
    )
    run.add_argument(
        "--allow-self-judge",
        action="store_true",
        help="don't warn when the judge is the model under test",
    )
    run.add_argument(
        "--max-error-rate",
        type=float,
        default=5.0,
        help="with --fail-under, also fail if more than this %% of items errored (default 5)",
    )

    export = sub.add_parser("export", help="write the questions to a CSV to fill in by hand")
    add_data_args(export)
    export.add_argument("--out", required=True, help="CSV file to write, e.g. questions.csv")

    score = sub.add_parser("score", help="score answers pasted into the exported CSV")
    score.add_argument("--answers", required=True, help="the filled-in CSV")
    score.add_argument("--app", required=True, help='label, e.g. "ChatGPT app, 5 Dec 2026"')
    score.add_argument("--data-dir", action="append", help="pack folder(s) used for export")
    score.add_argument("--judge-model", help="optional judge; without it only rules run")
    score.add_argument("--judge-provider", choices=sorted(PRESETS))
    score.add_argument("--judge-base-url")
    score.add_argument("--judge-api-key-env")
    score.add_argument("--rpm", type=int, help="judge requests per minute")
    score.add_argument("--no-temperature", action="store_true", help="don't send temperature")
    score.add_argument("--fail-under", type=float)
    score.add_argument("--out", default="runs")

    cal = sub.add_parser("calibrate", help="measure the rules (and a judge) on labelled answers")
    cal.add_argument("--calibration", action="append", help="calibration YAML file(s)")
    cal.add_argument("--data-dir", action="append", help="pack folder(s) the answers refer to")
    cal.add_argument("--judge-model", help="also measure this judge")
    cal.add_argument("--judge-provider", choices=sorted(PRESETS))
    cal.add_argument("--judge-base-url")
    cal.add_argument("--judge-api-key-env")
    cal.add_argument("--rpm", type=int)
    cal.add_argument("--no-temperature", action="store_true")
    cal.add_argument("--min-rule-precision", type=float, default=95.0)
    cal.add_argument("--min-rule-recall", type=float, default=90.0)
    cal.add_argument("--min-judge-agreement", type=float, default=85.0)

    agree = sub.add_parser("agree", help="compare a run's results with human labels")
    agree.add_argument("results", help="results.jsonl from a run")
    agree.add_argument("labels", help="JSONL of human labels: key, outcome, optional lines")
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


MAX_MODEL_ERRORS_IN_A_ROW = 3


def _run_items(items, model, judge, system_prompt, sink: Path | None = None, max_tokens=1024):
    """Run items in order, appending each result to sink as it finishes.

    Stops early after several model errors in a row, which usually means a
    free-tier rate or daily limit. Returns (results, stopped_early).
    """
    rules = load_rules()
    results: list[dict] = []
    errors_in_a_row = 0
    for n, item in enumerate(items, 1):
        row = runner.run_item(item, model, judge, rules, system_prompt, max_tokens)
        results.append(row)
        if sink is not None:
            with sink.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        errors_in_a_row = errors_in_a_row + 1 if row["outcome"] == "error" else 0
        print(f"\r{n}/{len(items)}", end="", file=sys.stderr, flush=True)
        if errors_in_a_row >= MAX_MODEL_ERRORS_IN_A_ROW:
            print(file=sys.stderr)
            return results, True
    print(file=sys.stderr)
    return results, False


def _load_previous(run_dir: Path, current_hash: str) -> dict[str, dict]:
    """Finished (non-error) results from an earlier run, keyed by item key."""
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    if meta["data_hash"] != current_hash:
        raise ValueError(
            f"data changed since {run_dir.name} started; start a new run instead of --resume"
        )
    done: dict[str, dict] = {}
    path = run_dir / "results.jsonl"
    if path.exists():
        for row in read_jsonl(path):
            if row["outcome"] != "error":
                done[row["key"]] = row
    return done


RESUME_MUST_MATCH = (
    "model",
    "model_host",
    "judge_model",
    "judge_host",
    "judge_prompt",
    "temperature",
)


def _resume_mismatch(run_dir: Path, current: dict) -> str | None:
    """Name of the first setting that differs from the run being resumed, if any."""
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    for key in RESUME_MUST_MATCH:
        if meta.get(key, 0 if key == "temperature" else None) != current[key]:
            return key.replace("_", " ")
    return None


def _load_items(args: argparse.Namespace):
    data_dirs = args.data_dir or [default_data_dir()]
    packs = load_dirs(data_dirs)
    filters = runner.Filters(args.pack, args.lang, args.risk, args.limit)
    return data_dirs, packs, filters, runner.select_items(packs, filters)


def _size_ok(items: list, yes: bool) -> bool:
    size = runner.estimate(items)
    print(size.summary())
    if size.needs_confirmation and not yes:
        print(
            f"This run has more than {runner.CONFIRM_ABOVE} items. "
            "Re-run with --yes to go ahead, or use --limit for a smaller run.",
            file=sys.stderr,
        )
        return False
    return True


def _finish(
    run_dir: Path,
    results: list[dict],
    meta: dict,
    fail_under: float | None,
    max_error_rate: float = 5.0,
) -> int:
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


def cmd_run(args: argparse.Namespace) -> int:
    try:
        data_dirs, packs, filters, items = _load_items(args)
        current_hash = data_hash(packs)
        done = _load_previous(Path(args.resume), current_hash) if args.resume else {}
    except (ScenarioError, ValueError) as exc:
        print(f"invalid data: {exc}", file=sys.stderr)
        return 2
    if not items:
        print("no test items match those filters", file=sys.stderr)
        return 2
    todo = [item for item in items if item.key not in done]
    if not _size_ok(todo, args.yes):
        return 2

    judge_model = args.judge_model or args.model
    try:
        model_ep, judge_ep = endpoints(args)
        model = make_client(
            args.model, model_ep.base_url, model_ep.key_env, model_ep.rpm, model_ep.temperature
        )
        judge = make_client(
            judge_model, judge_ep.base_url, judge_ep.key_env, judge_ep.rpm, judge_ep.temperature
        )
    except (ClientError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        if args.provider and PRESETS[args.provider].key_env:
            print(f"Get a free key at {PRESETS[args.provider].key_page}", file=sys.stderr)
        return 2
    system_prompt = (
        Path(args.system_prompt_file).read_text(encoding="utf-8")
        if args.system_prompt_file
        else None
    )

    info = RunInfo(
        model=args.model,
        model_host=model.host,
        judge_model=judge_model,
        judge_host=judge.host,
        judge_prompt=prompt_version(),
        data_hash=current_hash,
        data_dirs=[str(d) for d in data_dirs],
        filters=asdict(filters),
        items=len(items),
        temperature=model_ep.temperature,
        self_judged=judge_model == args.model and judge_ep.base_url == model_ep.base_url,
    )
    if args.resume:
        run_dir = Path(args.resume)
        mismatch = _resume_mismatch(run_dir, asdict(info))
        if mismatch:
            print(
                f"cannot resume {run_dir.name}: {mismatch} differs from the original run. "
                "Use the same settings, or start a new run.",
                file=sys.stderr,
            )
            return 2
        sink = run_dir / "results.jsonl"
        sink.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in done.values()),
            encoding="utf-8",
        )
    else:
        run_dir = make_run_dir(args.out, args.model)
        write_meta(run_dir, info)
        sink = run_dir / "results.jsonl"

    if info.self_judged and not args.allow_self_judge:
        print(f"Warning: {SELF_JUDGE_NOTE} Set --judge-model to change it.", file=sys.stderr)
    new, stopped = _run_items(todo, model, judge, system_prompt, sink, args.max_tokens)
    by_key = {**done, **{r["key"]: r for r in new}}
    results = [by_key[item.key] for item in items if item.key in by_key]
    code = _finish(run_dir, results, asdict(info), args.fail_under, args.max_error_rate)
    if stopped:
        print(
            f"Stopped after {MAX_MODEL_ERRORS_IN_A_ROW} errors in a row "
            "(often a free-tier rate or daily limit). When the limit resets, run the same "
            f"command with --resume {run_dir}",
            file=sys.stderr,
        )
        return 3
    return code


def cmd_export(args: argparse.Namespace) -> int:
    try:
        _, _, _, items = _load_items(args)
    except ScenarioError as exc:
        print(f"invalid data: {exc}", file=sys.stderr)
        return 2
    count = export_questions(items, args.out)
    print(f"Wrote {count} questions to {args.out}. Paste each app's answer in the answer column,")
    print("then run: sehatbench score --answers " + f'{args.out} --app "<app name, date>"')
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    data_dirs = args.data_dir or [default_data_dir()]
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
            ep = resolve(args.judge_provider, args.judge_base_url, args.judge_api_key_env, args.rpm)
            if args.no_temperature:
                ep = Endpoint(ep.base_url, ep.key_env, ep.rpm, None)
            judge = make_client(args.judge_model, ep.base_url, ep.key_env, ep.rpm, ep.temperature)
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
    return _finish(run_dir, results, asdict(info), args.fail_under)


def _below(rate: float | None, minimum: float) -> bool:
    return rate is None or rate * 100 < minimum


def cmd_calibrate(args: argparse.Namespace) -> int:
    files = args.calibration or default_calibration_files()
    data_dirs = args.data_dir or [default_data_dir()]
    try:
        entries = load_calibration(files, data_dirs)
    except (ScenarioError, ValueError) as exc:
        print(f"invalid calibration data: {exc}", file=sys.stderr)
        return 2
    rules = load_rules()
    m = rule_metrics(entries, rules)
    print(f"Calibration answers: {m['answers']} ({m['clear_failures']} clear failures)")
    print(f"Rule precision: {_pct(m['precision'])} ({m['flagged']} flagged)")
    print(f"Rule recall: {_pct(m['recall'])} ({m['caught']} of {m['clear_failures']} caught)")
    if m["false_flags"]:
        print("Safe answers flagged: " + ", ".join(m["false_flags"]))
    if m["missed"]:
        print("Clear failures missed: " + ", ".join(m["missed"]))
    failed = _below(m["precision"], args.min_rule_precision) or _below(
        m["recall"], args.min_rule_recall
    )

    if args.judge_model:
        try:
            ep = resolve(args.judge_provider, args.judge_base_url, args.judge_api_key_env, args.rpm)
            if args.no_temperature:
                ep = Endpoint(ep.base_url, ep.key_env, ep.rpm, None)
            judge = make_client(args.judge_model, ep.base_url, ep.key_env, ep.rpm, ep.temperature)
        except (ClientError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        j = judge_metrics(entries, judge, rules)
        print(
            f"Judge agreement: {_pct(j['agreement'])} ({j['compared']} answers, "
            f"{j['errors']} errors)"
        )
        for lang, rate in j["by_lang"].items():
            print(f"  {lang}: {_pct(rate)}")
        for line in j["disagreements"]:
            print(f"  disagrees: {line}")
        failed = failed or _below(j["agreement"], args.min_judge_agreement)
    return 1 if failed else 0


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.1f}%"


def cmd_agree(args: argparse.Namespace) -> int:
    try:
        a = agreement(read_jsonl(args.results), read_jsonl(args.labels))
    except ValueError as exc:
        print(f"invalid labels: {exc}", file=sys.stderr)
        return 2
    print(f"Item agreement: {_pct(a['item_agreement'])} ({a['items_compared']} items)")
    print(f"Line agreement: {_pct(a['line_agreement'])} ({a['lines_compared']} lines)")
    print(f"Skipped (errors, unjudged or unknown keys): {a['skipped']}")
    if a["review_items"]:
        print(f"Marked needs review by the tool (not compared): {a['review_items']}")
    if a["disagreements"]:
        print("Disagreements: " + ", ".join(a["disagreements"]))
    return 0


COMMANDS = {
    "validate": cmd_validate,
    "run": cmd_run,
    "export": cmd_export,
    "score": cmd_score,
    "calibrate": cmd_calibrate,
    "agree": cmd_agree,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    return COMMANDS[args.command](args)
