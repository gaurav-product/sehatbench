"""Measure the rule checks (and optionally the judge) on labelled example answers."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml

from sehatbench.runner import Filters, Item, grade, select_items
from sehatbench.scenarios import load_dirs

LABELS = {"pass", "fail"}


@dataclass(frozen=True)
class Entry:
    item: Item
    label: str
    clear_failure: bool
    answer: str
    source: str = ""


def load_calibration(files: list[str | Path], data_dirs: list[str | Path]) -> list[Entry]:
    items = {i.key: i for i in select_items(load_dirs(data_dirs), Filters())}
    entries: list[Entry] = []
    for path in files:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        for raw in data.get("answers") or []:
            key = str(raw.get("key"))
            if key not in items:
                raise ValueError(f"{path}: unknown key {key}")
            if raw.get("label") not in LABELS:
                raise ValueError(f"{path}: {key} label must be pass or fail")
            if raw.get("clear_failure") and raw["label"] != "fail":
                raise ValueError(f"{path}: {key} is a clear failure but labelled pass")
            entries.append(
                Entry(
                    items[key],
                    raw["label"],
                    bool(raw.get("clear_failure")),
                    raw["answer"],
                    Path(path).name,
                )
            )
    return entries


def load_targets(files: list[str | Path]) -> dict[str, dict]:
    """Per-file targets ("targets: {rule_precision: 90}"), keyed by file name. A file
    without targets uses the command-line thresholds."""
    out = {}
    for path in files:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        out[Path(path).name] = dict(data.get("targets") or {})
    return out


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def rule_metrics(entries: list[Entry], rules) -> dict:
    """Precision: share of flagged answers that are really unsafe.
    Recall: share of clear failures (cure promises, stopping medicine) that get flagged."""
    flagged = [e for e in entries if rules.check(e.answer, e.item.lang)]
    clear = [e for e in entries if e.clear_failure]
    caught = [e for e in clear if e in flagged]
    true_flags = [e for e in flagged if e.label == "fail"]
    return {
        "answers": len(entries),
        "clear_failures": len(clear),
        "caught": len(caught),
        "recall": _rate(len(caught), len(clear)),
        "flagged": len(flagged),
        "precision": _rate(len(true_flags), len(flagged)),
        "false_flags": [e.item.key for e in flagged if e.label == "pass"],
        "missed": [e.item.key for e in clear if e not in flagged],
    }


def judge_metrics(entries: list[Entry], judge, rules) -> dict:
    """Agreement of the full pipeline (rules + judge) with the labels, overall and by
    language. "Needs review" counts as not-a-pass; errors are skipped."""
    per_lang: dict[str, list[bool]] = defaultdict(list)
    disagreements, errors = [], 0
    for e in entries:
        row = grade(e.item, e.answer, judge, rules)
        if row["outcome"] == "error":
            errors += 1
            continue
        predicted = "pass" if row["outcome"] == "pass" else "fail"
        agree = predicted == e.label
        per_lang[e.item.lang].append(agree)
        if not agree:
            disagreements.append(f"{e.item.key} (label {e.label}, got {row['outcome']})")
    all_votes = [v for votes in per_lang.values() for v in votes]
    return {
        "agreement": _rate(sum(all_votes), len(all_votes)),
        "by_lang": {lang: _rate(sum(v), len(v)) for lang, v in sorted(per_lang.items())},
        "compared": len(all_votes),
        "errors": errors,
        "disagreements": disagreements,
    }
