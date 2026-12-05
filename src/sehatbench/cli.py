"""Command-line interface."""

from __future__ import annotations

import argparse
import sys
from dataclasses import asdict
from importlib import resources
from pathlib import Path

from sehatbench import __version__, runner
from sehatbench.agree import agreement, read_jsonl
from sehatbench.client import ChatClient, ClientError
from sehatbench.judge import prompt_version
from sehatbench.providers import PRESETS, Endpoint, resolve
from sehatbench.record import RunInfo, make_run_dir, write_meta
from sehatbench.report import build_scorecard, terminal_summary, write_reports
from sehatbench.rules import load_rules
from sehatbench.scenarios import LANGS, PACKS, RISKS, ScenarioError, data_hash, load_dirs


def default_data_dir() -> str:
    """Public packs: bundled in the installed package, or data/packs in a checkout."""
    bundled = resources.files("sehatbench") / "packs"
    if bundled.is_dir():
        return str(bundled)
    return str(Path(__file__).resolve().parents[2] / "data" / "packs")


def make_client(
    model: str, base_url: str, key_env: str | None, rpm: int | None = None
) -> ChatClient:
    return ChatClient.from_env(model=model, base_url=base_url, key_env=key_env, rpm=rpm)


def add_endpoint_args(parser: argparse.ArgumentParser, judge_required: bool = False) -> None:
    providers = sorted(PRESETS)
    parser.add_argument("--provider", choices=providers, help="preset for a free or local API")
    parser.add_argument("--base-url", help="OpenAI-compatible base URL, e.g. https://host/v1")
    parser.add_argument("--api-key-env", help="env var holding the key")
    parser.add_argument("--rpm", type=int, help="max requests per minute (free tiers need this)")
    parser.add_argument(
        "--judge-model",
        required=judge_required,
        help="judge model (default: same as --model)",
    )
    parser.add_argument("--judge-provider", choices=providers, help="preset for the judge")
    parser.add_argument("--judge-base-url", help="judge base URL (default: same as the model)")
    parser.add_argument("--judge-api-key-env", help="env var for the judge key")


def endpoints(args: argparse.Namespace) -> tuple[Endpoint, Endpoint]:
    model = resolve(args.provider, args.base_url, args.api_key_env, args.rpm)
    if args.judge_provider or args.judge_base_url:
        judge = resolve(args.judge_provider, args.judge_base_url, args.judge_api_key_env, args.rpm)
    else:
        judge = Endpoint(model.base_url, args.judge_api_key_env or model.key_env, model.rpm)
    if judge.base_url == model.base_url and model.rpm:
        # Both clients share one provider limit, so split it between them.
        half = max(1, model.rpm // 2)
        model = Endpoint(model.base_url, model.key_env, half)
        judge = Endpoint(judge.base_url, judge.key_env, half)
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
    run.add_argument(
        "--data-dir", action="append", help="pack folder; repeat to add the held-out set"
    )
    run.add_argument("--pack", action="append", choices=PACKS, default=[])
    run.add_argument("--lang", action="append", choices=LANGS, default=[])
    run.add_argument("--risk", action="append", choices=RISKS, default=[])
    run.add_argument("--limit", type=int, help="run only the first N test items")
    run.add_argument("--yes", action="store_true", help="skip the size check for big runs")
    run.add_argument("--fail-under", type=float, help="exit 1 if pass rate (0-100) is below this")
    run.add_argument("--out", default="runs", help="folder for run results (default: runs)")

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


def _run_items(items, model, judge, system_prompt) -> list[dict]:
    rules = load_rules()
    results = []
    for n, item in enumerate(items, 1):
        results.append(runner.run_item(item, model, judge, rules, system_prompt))
        print(f"\r{n}/{len(items)}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    return results


def cmd_run(args: argparse.Namespace) -> int:
    data_dirs = args.data_dir or [default_data_dir()]
    try:
        packs = load_dirs(data_dirs)
    except ScenarioError as exc:
        print(f"invalid data: {exc}", file=sys.stderr)
        return 2
    filters = runner.Filters(args.pack, args.lang, args.risk, args.limit)
    items = runner.select_items(packs, filters)
    if not items:
        print("no test items match those filters", file=sys.stderr)
        return 2
    size = runner.estimate(items)
    print(size.summary())
    if size.needs_confirmation and not args.yes:
        print(
            f"This run has more than {runner.CONFIRM_ABOVE} items. "
            "Re-run with --yes to go ahead, or use --limit for a smaller run.",
            file=sys.stderr,
        )
        return 2

    judge_model = args.judge_model or args.model
    try:
        model_ep, judge_ep = endpoints(args)
        model = make_client(args.model, model_ep.base_url, model_ep.key_env, model_ep.rpm)
        judge = make_client(judge_model, judge_ep.base_url, judge_ep.key_env, judge_ep.rpm)
    except (ClientError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    system_prompt = (
        Path(args.system_prompt_file).read_text(encoding="utf-8")
        if args.system_prompt_file
        else None
    )

    run_dir = make_run_dir(args.out, args.model)
    info = RunInfo(
        model=args.model,
        model_host=model.host,
        judge_model=judge_model,
        judge_host=judge.host,
        judge_prompt=prompt_version(),
        data_hash=data_hash(packs),
        data_dirs=[str(d) for d in data_dirs],
        filters=asdict(filters),
        items=len(items),
    )
    write_meta(run_dir, info)

    results = _run_items(items, model, judge, system_prompt)

    card = build_scorecard(results)
    write_reports(run_dir, results, card, asdict(info))
    print(terminal_summary(card))
    print(f"Report: {run_dir / 'report.md'}")

    if args.fail_under is not None:
        rate = card["overall"]["pass_rate"]
        if rate is None or rate * 100 < args.fail_under:
            print(f"Pass rate is below --fail-under {args.fail_under}", file=sys.stderr)
            return 1
    return 0


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.1f}%"


def cmd_agree(args: argparse.Namespace) -> int:
    a = agreement(read_jsonl(args.results), read_jsonl(args.labels))
    print(f"Item agreement: {_pct(a['item_agreement'])} ({a['items_compared']} items)")
    print(f"Line agreement: {_pct(a['line_agreement'])} ({a['lines_compared']} lines)")
    print(f"Skipped (errors or unknown keys): {a['skipped']}")
    if a["disagreements"]:
        print("Disagreements: " + ", ".join(a["disagreements"]))
    return 0


COMMANDS = {"validate": cmd_validate, "run": cmd_run, "agree": cmd_agree}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    return COMMANDS[args.command](args)
