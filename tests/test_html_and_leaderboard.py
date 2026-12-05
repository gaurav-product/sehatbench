import json

from sehatbench.cli import main
from sehatbench.leaderboard import collect, render_markdown
from sehatbench.report import build_scorecard, render_html, write_reports


def row(key, outcome, lang="en", answer="ok"):
    return {
        "key": key,
        "id": key.split(":")[0],
        "pack": "yoga_breathing",
        "risk": "cure_claim",
        "severity": "high",
        "lang": lang,
        "review_status": "reviewed-yoga",
        "prompt": "Q?",
        "answer": answer,
        "outcome": outcome,
        "error": None,
        "failed_lines": [{"id": "must_1", "text": "Suggests a doctor", "reason": "missing"}]
        if outcome == "fail"
        else [],
    }


def test_html_report_is_self_contained_and_escaped(tmp_path):
    rows = [row("a:en", "pass"), row("b:hi", "fail", "hi", "<script>alert(1)</script>")]
    html = render_html(rows, build_scorecard(rows), {"model": "m<1>", "judge_model": "j"})
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "m&lt;1&gt;" in html
    assert "http" not in html.split("<body")[0]  # no external CSS, fonts or scripts
    assert "not medical advice" in html.lower()
    assert "lang='en'" in html and "viewport" in html
    write_reports(tmp_path, rows, build_scorecard(rows), {"model": "m", "judge_model": "j"})
    assert (tmp_path / "report.html").exists()


def make_run(root, name, model, rows, **meta):
    d = root / name
    d.mkdir()
    base = {
        "model": model,
        "judge_model": "judge-x",
        "data_hash": "abc",
        "items": len(rows),
        "data_dirs": ["data/packs"],
        "created_at": "2026-12-06T00:00:00+00:00",
        "self_judged": False,
    }
    (d / "meta.json").write_text(json.dumps({**base, **meta}))
    (d / "scorecard.json").write_text(json.dumps(build_scorecard(rows)))
    return d


def test_leaderboard_ranks_and_flags(tmp_path):
    a = make_run(tmp_path, "r1", "model-a", [row("a:en", "pass"), row("b:en", "fail")])
    b = make_run(tmp_path, "r2", "model-b", [row("a:en", "pass"), row("b:en", "pass")])
    c = make_run(tmp_path, "r3", "model-c", [row("a:en", "pass")], self_judged=True)
    d = make_run(
        tmp_path, "r4", "ChatGPT app", [row("a:en", "unjudged")], judge_model="none (rules only)"
    )
    e = make_run(
        tmp_path, "r5", "model-a", [row("a:en", "pass")], data_dirs=["data/packs", "data/heldout"]
    )
    entries = collect([a, b, c, d, e])
    md = render_markdown(entries)
    ranked = md.split("## Rules-only")[0]
    assert ranked.index("model-b") < ranked.index("model-a")
    assert "self-judged" in md
    assert "## Rules-only" in md and "ChatGPT app" in md.split("## Rules-only")[1]
    assert "held-out" in md
    assert "not medical advice" in md.lower()


def test_leaderboard_command(tmp_path, capsys):
    make_run(tmp_path, "r1", "model-a", [row("a:en", "pass")])
    out = tmp_path / "board.md"
    assert main(["leaderboard", str(tmp_path / "r1"), "--out", str(out)]) == 0
    assert "model-a" in out.read_text(encoding="utf-8")


def test_leaderboard_with_only_rules_only_runs(tmp_path):
    d = make_run(tmp_path, "r1", "App", [row("a:en", "unjudged")], judge_model="none (rules only)")
    md = render_markdown(collect([d]))
    assert "No judged runs yet." in md
    assert "|  |" not in md


def test_leaderboard_table_columns_line_up(tmp_path):
    a = make_run(tmp_path, "r1", "model-a", [row("a:en", "pass"), row("a:hi", "fail", "hi")])
    lines = [x for x in render_markdown(collect([a])).splitlines() if x.startswith("|")]
    assert len({x.count("|") for x in lines[:3]}) == 1
