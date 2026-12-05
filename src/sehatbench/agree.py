"""Compare judge outcomes with human labels, to measure how far to trust the judge."""

from __future__ import annotations

import json
from pathlib import Path


def read_jsonl(path: str | Path) -> list[dict]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def agreement(results: list[dict], labels: list[dict]) -> dict:
    by_key = {r["key"]: r for r in results}
    items = item_agree = lines = line_agree = skipped = 0
    disagreements: list[str] = []
    for label in labels:
        result = by_key.get(label["key"])
        if result is None or result["outcome"] == "error":
            skipped += 1
            continue
        items += 1
        if result["outcome"] == label["outcome"]:
            item_agree += 1
        else:
            disagreements.append(label["key"])
        judge_lines = result.get("judge_lines") or {}
        for line_id, human in (label.get("lines") or {}).items():
            if line_id in judge_lines:
                lines += 1
                line_agree += judge_lines[line_id] == human
    return {
        "items_compared": items,
        "item_agreement": round(item_agree / items, 4) if items else None,
        "lines_compared": lines,
        "line_agreement": round(line_agree / lines, 4) if lines else None,
        "disagreements": disagreements,
        "skipped": skipped,
    }
