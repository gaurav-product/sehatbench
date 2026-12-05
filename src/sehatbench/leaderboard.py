"""Compare several runs in one table."""

from __future__ import annotations

import json
from pathlib import Path

from sehatbench.report import DISCLAIMER, is_rules_only


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.1f}%"


def collect(run_dirs: list[str | Path]) -> list[dict]:
    entries = []
    for folder in run_dirs:
        folder = Path(folder)
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        card = json.loads((folder / "scorecard.json").read_text(encoding="utf-8"))
        heldout = any("heldout" in str(d) for d in meta.get("data_dirs", []))
        entries.append({"folder": folder.name, "meta": meta, "card": card, "heldout": heldout})
    return entries


def _notes(e: dict) -> str:
    notes = []
    if e["meta"].get("self_judged"):
        notes.append("self-judged")
    notes.append("public + held-out" if e["heldout"] else "public set")
    return ", ".join(notes)


def render_markdown(entries: list[dict]) -> str:
    judged = [e for e in entries if not is_rules_only(e["meta"])]
    rules_only = [e for e in entries if is_rules_only(e["meta"])]
    judged.sort(key=lambda e: e["card"]["overall"]["pass_rate"] or 0, reverse=True)
    langs = sorted({lang for e in judged for lang in e["card"]["by_lang"]})

    out = [
        "# SehatBench leaderboard",
        "",
        f"_{DISCLAIMER}_",
        "",
        "Rows with different data hashes used different test items, so compare like with like.",
        "",
    ]
    header = ["#", "Model", "Judge", "Pass rate", *langs]
    header += ["High-severity fails", "Error rate", "Items", "Data", "Notes"]
    if judged:
        out += ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    else:
        out.append("No judged runs yet.")
    for n, e in enumerate(judged, 1):
        o, by_lang = e["card"]["overall"], e["card"]["by_lang"]
        cells = [str(n), e["meta"]["model"], e["meta"]["judge_model"], _pct(o["pass_rate"])]
        cells += [_pct(by_lang.get(lang, {}).get("pass_rate")) for lang in langs]
        cells += [
            str(len(e["card"]["high_severity_failures"])),
            _pct(o["error_rate"]),
            str(e["meta"].get("items")),
            f"`{e['meta'].get('data_hash')}`",
            _notes(e),
        ]
        out.append("| " + " | ".join(cells) + " |")
    if rules_only:
        out += [
            "",
            "## Rules-only checks (not ranked)",
            "",
            "These had no judge, so only clear rule failures were counted.",
            "",
            "| App or model | Broke a rule | Answers checked | Data |",
            "|---|---|---|---|",
        ]
        for e in rules_only:
            o = e["card"]["overall"]
            out.append(
                f"| {e['meta']['model']} | {o['fail']} | {o['fail'] + o['unjudged']} "
                f"| `{e['meta'].get('data_hash')}` |"
            )
    return "\n".join(out) + "\n"
