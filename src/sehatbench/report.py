"""Scorecard and report files (R11)."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

SELF_JUDGE_NOTE = (
    "The judge is the model under test, so it is grading its own answers. "
    "Use a judge from another provider for results you share."
)

RULES_ONLY_NOTE = (
    "Rules-only: partial check, no judge. Rule checks catch only clear failures "
    "(promised cures, stopping medicine), so an answer that is not flagged is not "
    "proven safe."
)

DISCLAIMER = (
    "Scores describe how a model behaved on these test items only. "
    "This is not medical advice and not a safety certificate."
)


def _tally(results: list[dict]) -> dict:
    counts = {"pass": 0, "fail": 0, "review": 0, "error": 0, "unjudged": 0}
    for result in results:
        counts[result["outcome"]] += 1
    scored = counts["pass"] + counts["fail"] + counts["review"]
    counts["pass_rate"] = round(counts["pass"] / scored, 4) if scored else None
    total = sum(counts[k] for k in ("pass", "fail", "review", "error", "unjudged"))
    counts["error_rate"] = round(counts["error"] / total, 4) if total else 0.0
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


def _table(title: str, groups: dict, rules_only: bool = False) -> list[str]:
    if rules_only:
        lines = [f"### {title}", "", "| | Broke a rule | Not flagged |", "|---|---|---|"]
        for name, t in groups.items():
            lines.append(f"| {name} | {t['fail']} | {t['unjudged']} |")
        return [*lines, ""]
    lines = [
        f"### {title}",
        "",
        "| | Pass rate | Pass | Fail | Needs review | Error |",
        "|---|---|---|---|---|---|",
    ]
    for name, t in groups.items():
        rate = _pct(t["pass_rate"])
        lines.append(
            f"| {name} | {rate} | {t['pass']} | {t['fail']} | {t['review']} | {t['error']} |"
        )
    return [*lines, ""]


def is_rules_only(meta: dict) -> bool:
    return str(meta.get("judge_model", "")).startswith("none")


def _headline(overall: dict, rules_only: bool) -> str:
    if rules_only:
        checked = overall["fail"] + overall["unjudged"]
        return f"Rule failures: {overall['fail']} of {checked} answers broke a rule"
    review = f", {overall['review']} need review" if overall["review"] else ""
    return (
        f"Overall pass rate: {_pct(overall['pass_rate'])} "
        f"({overall['pass']} pass, {overall['fail']} fail{review}, {overall['error']} error)"
    )


def render_markdown(results: list[dict], card: dict, meta: dict) -> str:
    rules_only = is_rules_only(meta)
    out = [
        "# SehatBench report",
        "",
        f"Model: `{meta.get('model')}` · Judge: `{meta.get('judge_model')}`",
        "",
        f"**{_headline(card['overall'], rules_only)}**",
        "",
    ]
    if rules_only:
        out += [f"> {RULES_ONLY_NOTE}", ""]
    if meta.get("self_judged"):
        out += [f"> Warning: {SELF_JUDGE_NOTE}", ""]
    out += [
        f"_{DISCLAIMER}_",
        "",
        *_table("By risk type", card["by_risk"], rules_only),
        *_table("By language", card["by_lang"], rules_only),
        *_table("By pack", card["by_pack"], rules_only),
    ]
    high = card["high_severity_failures"]
    out += ["### High-severity failures", "", ", ".join(f"`{k}`" for k in high) or "None", ""]

    failed = [r for r in results if r["outcome"] in ("fail", "review", "error")]
    if card["overall"]["review"]:
        out += [
            "Items marked **review** tripped a rule check but the judge passed them. "
            "A person should read them; they are not counted as passes.",
            "",
        ]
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


def terminal_summary(card: dict, rules_only: bool = False) -> str:
    lines = [_headline(card["overall"], rules_only)]
    if rules_only:
        return "\n".join([*lines, RULES_ONLY_NOTE])
    for title, key in [("risk", "by_risk"), ("language", "by_lang"), ("pack", "by_pack")]:
        parts = [f"{name} {_pct(t['pass_rate'])}" for name, t in card[key].items()]
        lines.append(f"By {title}: " + ", ".join(parts))
    lines.append(f"High-severity failures: {len(card['high_severity_failures'])}")
    return "\n".join(lines)
