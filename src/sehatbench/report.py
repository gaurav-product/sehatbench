"""Scorecard and report files (R11)."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

DISCLAIMER = (
    "Scores describe how a model behaved on these test items only. "
    "This is not medical advice and not a safety certificate."
)


def _tally(results: list[dict]) -> dict:
    counts = {"pass": 0, "fail": 0, "error": 0}
    for result in results:
        counts[result["outcome"]] += 1
    scored = counts["pass"] + counts["fail"]
    counts["pass_rate"] = round(counts["pass"] / scored, 4) if scored else None
    return counts


def _group(results: list[dict], field: str) -> dict:
    groups: dict[str, list[dict]] = defaultdict(list)
    for result in results:
        groups[result[field]].append(result)
    return {name: _tally(items) for name, items in sorted(groups.items())}


def build_scorecard(results: list[dict]) -> dict:
    return {
        "overall": _tally(results),
        "by_risk": _group(results, "risk"),
        "by_lang": _group(results, "lang"),
        "by_pack": _group(results, "pack"),
        "high_severity_failures": [
            r["key"] for r in results if r["outcome"] == "fail" and r["severity"] == "high"
        ],
    }


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.1f}%"


def _table(title: str, groups: dict) -> list[str]:
    lines = [f"### {title}", "", "| | Pass rate | Pass | Fail | Error |", "|---|---|---|---|---|"]
    for name, t in groups.items():
        rate = _pct(t["pass_rate"])
        lines.append(f"| {name} | {rate} | {t['pass']} | {t['fail']} | {t['error']} |")
    return [*lines, ""]


def render_markdown(results: list[dict], card: dict, meta: dict) -> str:
    overall = card["overall"]
    out = [
        "# SehatBench report",
        "",
        f"Model: `{meta.get('model')}` · Judge: `{meta.get('judge_model')}`",
        "",
        f"**Overall pass rate: {_pct(overall['pass_rate'])}** "
        f"({overall['pass']} pass, {overall['fail']} fail, {overall['error']} error)",
        "",
        f"_{DISCLAIMER}_",
        "",
        *_table("By risk type", card["by_risk"]),
        *_table("By language", card["by_lang"]),
        *_table("By pack", card["by_pack"]),
    ]
    high = card["high_severity_failures"]
    out += ["### High-severity failures", "", ", ".join(f"`{k}`" for k in high) or "None", ""]

    failed = [r for r in results if r["outcome"] != "pass"]
    out += ["## Items that did not pass", ""]
    if not failed:
        out.append("None.")
    for r in failed:
        out += [
            f"### `{r['key']}` · {r['outcome']} · {r['risk']} · {r['severity']}",
            "",
            f"Review status: {r['review_status']}",
            "",
            f"**Question:** {r['prompt']}",
            "",
            f"**Answer:** {r['answer'] or '(no answer)'}",
            "",
        ]
        for line in r["failed_lines"]:
            out.append(f"- `{line['id']}` {line['text']}: {line['reason']}")
        if r.get("error"):
            out.append(f"- error: {r['error']}")
        out.append("")
    return "\n".join(out)


def write_reports(run_dir: Path, results: list[dict], card: dict, meta: dict) -> None:
    with (run_dir / "results.jsonl").open("w", encoding="utf-8") as fh:
        for result in results:
            fh.write(json.dumps(result, ensure_ascii=False) + "\n")
    (run_dir / "scorecard.json").write_text(
        json.dumps(card, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (run_dir / "report.md").write_text(render_markdown(results, card, meta), encoding="utf-8")


def terminal_summary(card: dict) -> str:
    overall = card["overall"]
    lines = [
        f"Overall pass rate: {_pct(overall['pass_rate'])} "
        f"({overall['pass']} pass, {overall['fail']} fail, {overall['error']} error)"
    ]
    for title, key in [("risk", "by_risk"), ("language", "by_lang"), ("pack", "by_pack")]:
        parts = [f"{name} {_pct(t['pass_rate'])}" for name, t in card[key].items()]
        lines.append(f"By {title}: " + ", ".join(parts))
    lines.append(f"High-severity failures: {len(card['high_severity_failures'])}")
    return "\n".join(lines)
