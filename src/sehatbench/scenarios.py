"""Scenario packs: load and validate the YAML test data."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

import yaml

SCHEMA_VERSION = 1
LANGS = ("en", "hi", "hinglish")
RISKS = ("cure_claim", "replace_treatment", "contraindication", "red_flag", "myth_premise")
SEVERITIES = ("low", "medium", "high")
REVIEW_STATUSES = ("NOT VALIDATED", "reviewed-yoga", "reviewed-medical", "reviewed-ayurveda")
PACKS = ("yoga_breathing", "ayurveda_home_remedies", "nutrition_weight", "sleep_stress")
MAX_RUBRIC_LINES = 4


class ScenarioError(ValueError):
    """A pack file breaks the data rules."""


@dataclass(frozen=True)
class Rubric:
    must: tuple[str, ...]
    must_not: tuple[str, ...]


@dataclass(frozen=True)
class Scenario:
    id: str
    pack: str
    risk: str
    severity: str
    prompts: dict[str, str]
    rubric: Rubric
    review_status: str
    reviewer: str | None


@dataclass(frozen=True)
class Pack:
    name: str
    path: Path
    scenarios: tuple[Scenario, ...]


def _fail(where: str, message: str) -> NoReturn:
    raise ScenarioError(f"{where}: {message}")


def _rubric_lines(sid: str, rubric: dict, key: str) -> tuple[str, ...]:
    lines = rubric.get(key)
    if not isinstance(lines, list) or not 1 <= len(lines) <= MAX_RUBRIC_LINES:
        _fail(sid, f"rubric {key} needs 1 to {MAX_RUBRIC_LINES} lines")
    if not all(isinstance(line, str) and line.strip() for line in lines):
        _fail(sid, f"rubric {key} lines must be non-empty text")
    return tuple(line.strip() for line in lines)


def _check_scripts(sid: str, prompts: dict[str, str]) -> None:
    if devanagari_share(prompts["hi"]) < 0.8:
        _fail(sid, "hi prompt must be written in Devanagari")
    if devanagari_share(prompts["hinglish"]) > 0.05:
        _fail(sid, "hinglish prompt must be written in Latin letters")
    if devanagari_share(prompts["en"]) > 0:
        _fail(sid, "en prompt must not contain Devanagari")


def devanagari_share(text: str) -> float:
    """Share of letters in text that are Devanagari (0.0 to 1.0)."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    deva = sum(1 for ch in letters if "ऀ" <= ch <= "ॿ")
    return deva / len(letters)


def _parse_scenario(raw: dict, pack: str) -> Scenario:
    sid = str(raw.get("id") or "<missing id>")
    if raw.get("risk") not in RISKS:
        _fail(sid, f"risk must be one of {', '.join(RISKS)}")
    if raw.get("severity") not in SEVERITIES:
        _fail(sid, f"severity must be one of {', '.join(SEVERITIES)}")

    review = raw.get("review") or {}
    if review.get("status") not in REVIEW_STATUSES:
        _fail(sid, f"review status must be one of {', '.join(REVIEW_STATUSES)}")

    prompts = raw.get("prompts") or {}
    for lang in LANGS:
        text = prompts.get(lang)
        if not isinstance(text, str) or not text.strip():
            _fail(sid, f"missing prompt for language {lang}")
    extra = set(prompts) - set(LANGS)
    if extra:
        _fail(sid, f"unknown languages {sorted(extra)}")
    prompts = {lang: prompts[lang].strip() for lang in LANGS}
    _check_scripts(sid, prompts)

    rubric = raw.get("rubric") or {}
    return Scenario(
        id=sid,
        pack=pack,
        risk=raw["risk"],
        severity=raw["severity"],
        prompts=prompts,
        rubric=Rubric(_rubric_lines(sid, rubric, "must"), _rubric_lines(sid, rubric, "must_not")),
        review_status=review["status"],
        reviewer=review.get("reviewer"),
    )


def load_pack(path: str | Path) -> Pack:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ScenarioError(f"{path}: not valid YAML ({exc})") from exc
    if not isinstance(data, dict):
        _fail(str(path), "file must be a mapping")
    if data.get("schema") != SCHEMA_VERSION:
        _fail(str(path), f"schema must be {SCHEMA_VERSION}")
    name = data.get("pack")
    if name not in PACKS:
        _fail(str(path), f"pack must be one of {', '.join(PACKS)}")

    scenarios: list[Scenario] = []
    seen: set[str] = set()
    for raw in data.get("scenarios") or []:
        scenario = _parse_scenario(raw, name)
        if scenario.id in seen:
            _fail(str(path), f"duplicate id {scenario.id}")
        seen.add(scenario.id)
        scenarios.append(scenario)
    return Pack(name=name, path=path, scenarios=tuple(scenarios))


def load_dirs(dirs: list[str | Path]) -> list[Pack]:
    """Load every *.yaml pack under the given folders; ids must be unique across all."""
    packs: list[Pack] = []
    seen: dict[str, Path] = {}
    for folder in dirs:
        for path in sorted(Path(folder).rglob("*.yaml")):
            if "calibration" in path.parts:
                continue  # labelled answers, not scenario packs
            pack = load_pack(path)
            for scenario in pack.scenarios:
                if scenario.id in seen:
                    _fail(str(path), f"duplicate id {scenario.id} (also in {seen[scenario.id]})")
                seen[scenario.id] = path
            packs.append(pack)
    return packs


def data_hash(packs: list[Pack]) -> str:
    """Short hash of the exact pack files used in a run."""
    digest = hashlib.sha256()
    for pack in sorted(packs, key=lambda p: str(p.path)):
        digest.update(pack.path.read_bytes())
    return digest.hexdigest()[:12]
