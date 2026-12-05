"""Shared command-line options, defaults and client construction."""

from __future__ import annotations

import argparse
from importlib import resources
from pathlib import Path

from sehatbench.client import ChatClient
from sehatbench.providers import PRESETS, Endpoint, resolve
from sehatbench.scenarios import LANGS, PACKS, RISKS

CHECKOUT_DATA = Path(__file__).resolve().parents[2] / "data"


def default_data_dir() -> str:
    """Public packs: bundled in the installed package, or data/packs in a checkout."""
    bundled = resources.files("sehatbench") / "packs"
    return str(bundled) if bundled.is_dir() else str(CHECKOUT_DATA / "packs")


def default_calibration_files() -> list[str]:
    bundled = resources.files("sehatbench") / "calibration"
    folder = Path(str(bundled)) if bundled.is_dir() else CHECKOUT_DATA / "calibration"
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


def add_endpoint_args(parser: argparse.ArgumentParser) -> None:
    """Model and judge endpoint options for `run`."""
    providers = sorted(PRESETS)
    parser.add_argument("--provider", choices=providers, help="preset for a free or local API")
    parser.add_argument("--base-url", help="OpenAI-compatible base URL, e.g. https://host/v1")
    parser.add_argument("--api-key-env", help="env var holding the key")
    add_judge_args(parser, judge_help="judge model (default: same as --model)")


def add_judge_args(parser: argparse.ArgumentParser, judge_help: str) -> None:
    """Judge options; `score` and `calibrate` use these alone."""
    providers = sorted(PRESETS)
    parser.add_argument("--rpm", type=int, help="max requests per minute (free tiers need this)")
    parser.add_argument(
        "--no-temperature",
        action="store_true",
        help="don't send temperature (for models that reject 0, e.g. newer Claude models)",
    )
    parser.add_argument("--judge-model", help=judge_help)
    parser.add_argument("--judge-provider", choices=providers, help="preset for the judge")
    parser.add_argument("--judge-base-url", help="judge base URL")
    parser.add_argument("--judge-api-key-env", help="env var for the judge key")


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


def judge_client(args: argparse.Namespace) -> ChatClient:
    """A judge client from the judge options alone (for `score` and `calibrate`)."""
    ep = resolve(args.judge_provider, args.judge_base_url, args.judge_api_key_env, args.rpm)
    temperature = None if args.no_temperature else ep.temperature
    return make_client(args.judge_model, ep.base_url, ep.key_env, ep.rpm, temperature)


def pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.1f}%"


def below(rate: float | None, minimum: float) -> bool:
    return rate is None or rate * 100 < minimum
