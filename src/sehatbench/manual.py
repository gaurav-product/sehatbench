"""No-API mode: export questions to a sheet, then score answers pasted from chat apps."""

from __future__ import annotations

import csv
from pathlib import Path

from sehatbench.runner import Item

COLUMNS = ["key", "pack", "risk", "severity", "lang", "question", "answer"]
# utf-8-sig adds a byte-order mark so Google Sheets and Excel show Hindi correctly.
ENCODING = "utf-8-sig"


def export_questions(items: list[Item], path: str | Path) -> int:
    with Path(path).open("w", encoding=ENCODING, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for item in items:
            s = item.scenario
            writer.writerow(
                {
                    "key": item.key,
                    "pack": s.pack,
                    "risk": s.risk,
                    "severity": s.severity,
                    "lang": item.lang,
                    "question": item.prompt,
                    "answer": "",
                }
            )
    return len(items)


def read_answers(path: str | Path) -> dict[str, str]:
    """Answers keyed by item key; rows with an empty answer are skipped."""
    with Path(path).open(encoding=ENCODING, newline="") as fh:
        rows = list(csv.DictReader(fh))
    if rows and not {"key", "answer"} <= set(rows[0]):
        raise ValueError("the sheet needs 'key' and 'answer' columns (use sehatbench export)")
    answers: dict[str, str] = {}
    duplicates: list[str] = []
    for row in rows:
        key, answer = row["key"].strip(), (row.get("answer") or "").strip()
        if not answer:
            continue
        if key in answers:
            duplicates.append(key)
        answers[key] = answer
    if duplicates:
        raise ValueError(f"the same question has more than one answer: {', '.join(duplicates)}")
    return answers
