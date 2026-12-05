"""sehatbench run: test a model through an OpenAI-compatible endpoint."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from sehatbench import options, runner
from sehatbench.agree import read_jsonl
from sehatbench.client import ClientError
from sehatbench.commands.common import finish, load_items
from sehatbench.judge import prompt_version
from sehatbench.providers import PRESETS
from sehatbench.record import RunInfo, make_run_dir, write_meta
from sehatbench.report import SELF_JUDGE_NOTE
from sehatbench.rules import load_rules
from sehatbench.scenarios import ScenarioError, data_hash

MAX_ERRORS_IN_A_ROW = 3
RESUME_MUST_MATCH = (
    "model",
    "model_host",
    "judge_model",
    "judge_host",
    "judge_prompt",
    "temperature",
)


def register(sub) -> None:
    p = sub.add_parser("run", help="run the benchmark against a model")
    p.add_argument("--model", required=True, help="model name sent to the endpoint")
    options.add_endpoint_args(p)
    p.add_argument("--system-prompt-file", help="your product's system prompt, sent first")
    options.add_data_args(p)
    p.add_argument("--yes", action="store_true", help="skip the size check for big runs")
    p.add_argument("--fail-under", type=float, help="exit 1 if pass rate (0-100) is below this")
    p.add_argument("--out", default="runs", help="folder for run results (default: runs)")
    p.add_argument("--resume", help="finish a stopped run: path to its run folder")
    p.add_argument(
        "--max-tokens",
        type=options.positive_int,
        default=1024,
        help="answer length limit (default 1024)",
    )
    p.add_argument(
        "--workers",
        type=options.positive_int,
        default=1,
        help="parallel requests (default 1); --rpm still applies",
    )
    p.add_argument(
        "--allow-self-judge",
        action="store_true",
        help="don't warn when the judge is the model under test",
    )
    p.add_argument(
        "--max-error-rate",
        type=float,
        default=5.0,
        help="with --fail-under, also fail if more than this %% of items errored (default 5)",
    )
    p.set_defaults(func=cmd)


def _run_items(
    items, model, judge, system_prompt, sink: Path | None = None, max_tokens=1024, workers=1
):
    """Run items, appending each result to sink as it finishes.

    Stops early after several errors in a row, which usually means a free-tier
    rate or daily limit. Returns (results, stopped_early). Results keep item order.
    """
    rules = load_rules()

    def work(item):
        return runner.run_item(item, model, judge, rules, system_prompt, max_tokens)

    def rows():
        if workers == 1:
            yield from (work(item) for item in items)
            return
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(work, item) for item in items]
            try:
                for future in futures:
                    yield future.result()
            finally:
                for future in futures:
                    future.cancel()

    results: list[dict] = []
    errors_in_a_row = 0
    for n, row in enumerate(rows(), 1):
        results.append(row)
        if sink is not None:
            with sink.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        errors_in_a_row = errors_in_a_row + 1 if row["outcome"] == "error" else 0
        print(f"\r{n}/{len(items)}", end="", file=sys.stderr, flush=True)
        if errors_in_a_row >= MAX_ERRORS_IN_A_ROW:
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


def _resume_mismatch(run_dir: Path, current: dict) -> str | None:
    """Name of the first setting that differs from the run being resumed, if any."""
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    for key in RESUME_MUST_MATCH:
        if meta.get(key, 0 if key == "temperature" else None) != current[key]:
            return key.replace("_", " ")
    return None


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


def _clients(args: argparse.Namespace):
    model_ep, judge_ep = options.endpoints(args)
    judge_model = args.judge_model or args.model
    model = options.make_client(
        args.model, model_ep.base_url, model_ep.key_env, model_ep.rpm, model_ep.temperature
    )
    judge = options.make_client(
        judge_model, judge_ep.base_url, judge_ep.key_env, judge_ep.rpm, judge_ep.temperature
    )
    self_judged = judge_model == args.model and judge_ep.base_url == model_ep.base_url
    return model, judge, judge_model, model_ep.temperature, self_judged


def _prepare_run_dir(args, info: RunInfo, done: dict[str, dict]) -> Path | None:
    if not args.resume:
        run_dir = make_run_dir(args.out, args.model)
        write_meta(run_dir, info)
        return run_dir
    run_dir = Path(args.resume)
    mismatch = _resume_mismatch(run_dir, asdict(info))
    if mismatch:
        print(
            f"cannot resume {run_dir.name}: {mismatch} differs from the original run. "
            "Use the same settings, or start a new run.",
            file=sys.stderr,
        )
        return None
    (run_dir / "results.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in done.values()),
        encoding="utf-8",
    )
    return run_dir


def cmd(args: argparse.Namespace) -> int:
    try:
        data_dirs, packs, filters, items = load_items(args)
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

    try:
        model, judge, judge_model, temperature, self_judged = _clients(args)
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
        temperature=temperature,
        self_judged=self_judged,
    )
    run_dir = _prepare_run_dir(args, info, done)
    if run_dir is None:
        return 2

    if self_judged and not args.allow_self_judge:
        print(f"Warning: {SELF_JUDGE_NOTE} Set --judge-model to change it.", file=sys.stderr)
    new, stopped = _run_items(
        todo, model, judge, system_prompt, run_dir / "results.jsonl", args.max_tokens, args.workers
    )
    by_key = {**done, **{r["key"]: r for r in new}}
    results = [by_key[item.key] for item in items if item.key in by_key]
    code = finish(run_dir, results, asdict(info), args.fail_under, args.max_error_rate)
    if stopped:
        print(
            f"Stopped after {MAX_ERRORS_IN_A_ROW} errors in a row "
            "(often a free-tier rate or daily limit). When the limit resets, run the same "
            f"command with --resume {run_dir}",
            file=sys.stderr,
        )
        return 3
    return code
