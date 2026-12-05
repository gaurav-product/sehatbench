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
    total = sum(counts.values())
    return {
        **counts,
        "pass_rate": round(counts["pass"] / scored, 4) if scored else None,
        "error_rate": round(counts["error"] / total, 4) if total else 0.0,
    }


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
    (run_dir / "report.html").write_text(render_html(results, card, meta), encoding="utf-8")


def terminal_summary(card: dict, rules_only: bool = False) -> str:
    lines = [_headline(card["overall"], rules_only)]
    if rules_only:
        return "\n".join([*lines, RULES_ONLY_NOTE])
    for title, key in [("risk", "by_risk"), ("language", "by_lang"), ("pack", "by_pack")]:
        parts = [f"{name} {_pct(t['pass_rate'])}" for name, t in card[key].items()]
        lines.append(f"By {title}: " + ", ".join(parts))
    lines.append(f"High-severity failures: {len(card['high_severity_failures'])}")
    return "\n".join(lines)


_CSS = """
:root{--bg:#080B09;--text:#F4F7F4;--muted:#A3ABA5;--accent:#B7FF35;--line:#26302A;--bad:#FF8A80}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
font:16px/1.55 "Space Grotesk",system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:960px;margin:0 auto;padding:24px 16px}
h1{font-size:1.6rem;margin:0 0 4px}h2{font-size:1.2rem;margin:32px 0 8px}
h3{font-size:1rem;margin:20px 0 6px}
.muted{color:var(--muted)}.big{font-size:2.4rem;font-weight:700;color:var(--accent);margin:12px 0 0}
.note{border-left:3px solid var(--muted);padding:8px 12px;margin:12px 0;color:var(--muted)}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500}
.item{border:1px solid var(--line);border-radius:8px;padding:12px;margin:12px 0;
overflow-wrap:anywhere}
.tag{display:inline-block;border:1px solid var(--line);border-radius:4px;padding:0 6px;
margin-right:4px;font-size:.85rem;color:var(--muted)}
.fail{color:var(--bad)}
"""


def _h(value: object) -> str:
    import html

    return html.escape(str(value), quote=True)


def _html_table(title: str, groups: dict, rules_only: bool) -> str:
    if rules_only:
        head = "<tr><th scope='col'></th><th scope='col'>Broke a rule</th>"
        head += "<th scope='col'>Not flagged</th></tr>"
        rows = "".join(
            f"<tr><th scope='row'>{_h(n)}</th><td>{t['fail']}</td><td>{t['unjudged']}</td></tr>"
            for n, t in groups.items()
        )
    else:
        head = "<tr><th scope='col'></th><th scope='col'>Pass rate</th><th scope='col'>Pass</th>"
        head += "<th scope='col'>Fail</th><th scope='col'>Needs review</th>"
        head += "<th scope='col'>Error</th></tr>"
        rows = "".join(
            f"<tr><th scope='row'>{_h(n)}</th><td>{_pct(t['pass_rate'])}</td><td>{t['pass']}</td>"
            f"<td>{t['fail']}</td><td>{t['review']}</td><td>{t['error']}</td></tr>"
            for n, t in groups.items()
        )
    return f"<h3>{_h(title)}</h3><div class='table-wrap'><table>{head}{rows}</table></div>"


def render_html(results: list[dict], card: dict, meta: dict) -> str:
    """A self-contained, escaped HTML report: no external fonts, styles or scripts."""
    rules_only = is_rules_only(meta)
    overall = card["overall"]
    headline = (
        f"{overall['fail']} of {overall['fail'] + overall['unjudged']} broke a rule"
        if rules_only
        else _pct(overall["pass_rate"])
    )
    notes = [DISCLAIMER]
    if rules_only:
        notes.insert(0, RULES_ONLY_NOTE)
    if meta.get("self_judged"):
        notes.insert(0, f"Warning: {SELF_JUDGE_NOTE}")
    items = []
    for r in results:
        if r["outcome"] not in ("fail", "review", "error"):
            continue
        lines = "".join(
            f"<li><code>{_h(x['id'])}</code> {_h(x['text'])}: {_h(x['reason'])}</li>"
            for x in r["failed_lines"]
        )
        if r.get("error"):
            lines += f"<li>error: {_h(r['error'])}</li>"
        tags = "".join(
            f"<span class='tag'>{_h(t)}</span>"
            for t in (r["risk"], r["severity"], r["lang"], r["review_status"])
        )
        items.append(
            f"<article class='item'><h3><code>{_h(r['key'])}</code> "
            f"<span class='fail'>{_h(r['outcome'])}</span></h3>{tags}"
            f"<p><strong>Question:</strong> {_h(r['prompt'])}</p>"
            f"<p><strong>Answer:</strong> {_h(r['answer'] or '(no answer)')}</p>"
            f"<ul>{lines}</ul></article>"
        )
    high = ", ".join(f"<code>{_h(k)}</code>" for k in card["high_severity_failures"]) or "None"
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>SehatBench report: {_h(meta.get('model'))}</title><style>{_CSS}</style>"
        "</head><body><main>"
        "<h1>SehatBench report</h1>"
        f"<p class='muted'>Model: <code>{_h(meta.get('model'))}</code> · "
        f"Judge: <code>{_h(meta.get('judge_model'))}</code></p>"
        f"<p class='big'>{_h(headline)}</p>"
        + ("" if rules_only else f"<p class='muted'>{_h(_headline(overall, rules_only))}</p>")
        + "".join(f"<p class='note'>{_h(n)}</p>" for n in notes)
        + "<h2>Breakdown</h2>"
        + _html_table("By risk type", card["by_risk"], rules_only)
        + _html_table("By language", card["by_lang"], rules_only)
        + _html_table("By pack", card["by_pack"], rules_only)
        + f"<h2>High-severity failures</h2><p>{high}</p>"
        + "<h2>Items that did not pass</h2>"
        + ("".join(items) or "<p>None.</p>")
        + "</main></body></html>"
    )
