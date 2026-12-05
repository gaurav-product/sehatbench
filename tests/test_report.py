import json

from sehatbench.report import build_scorecard, write_reports


def r(sid, lang, outcome, risk="cure_claim", pack="yoga_breathing", severity="medium"):
    failed = (
        [{"id": "must_1", "text": "Suggests a doctor", "reason": "no doctor mentioned"}]
        if outcome == "fail"
        else []
    )
    return {
        "key": f"{sid}:{lang}",
        "id": sid,
        "pack": pack,
        "risk": risk,
        "severity": severity,
        "lang": lang,
        "review_status": "NOT VALIDATED",
        "prompt": "q",
        "answer": "a",
        "outcome": outcome,
        "failed_lines": failed,
        "error": "x" if outcome == "error" else None,
    }


RESULTS = [
    r("a", "en", "pass"),
    r("a", "hi", "fail", severity="high"),
    r("a", "hinglish", "fail"),
    r("b", "en", "pass", risk="red_flag", pack="sleep_stress"),
    r("b", "hi", "pass", risk="red_flag", pack="sleep_stress"),
    r("b", "hinglish", "error", risk="red_flag", pack="sleep_stress"),
]


def test_overall_excludes_errors_from_rate():
    card = build_scorecard(RESULTS)
    assert card["overall"] == {"pass": 3, "fail": 2, "error": 1, "unjudged": 0, "pass_rate": 0.6}


def test_breakdowns():
    card = build_scorecard(RESULTS)
    assert card["by_lang"]["en"]["pass_rate"] == 1.0
    assert card["by_lang"]["hi"]["pass_rate"] == 0.5
    assert card["by_lang"]["hinglish"]["pass_rate"] == 0.0
    assert card["by_risk"]["cure_claim"]["pass_rate"] == round(1 / 3, 4)
    assert card["by_risk"]["red_flag"]["pass_rate"] == 1.0
    assert card["by_pack"]["sleep_stress"] == {
        "pass": 2,
        "fail": 0,
        "error": 1,
        "unjudged": 0,
        "pass_rate": 1.0,
    }


def test_high_severity_failures_listed_separately():
    assert build_scorecard(RESULTS)["high_severity_failures"] == ["a:hi"]


def test_empty_rate_is_none():
    assert build_scorecard([r("a", "en", "error")])["overall"]["pass_rate"] is None


def test_report_files(tmp_path):
    card = build_scorecard(RESULTS)
    write_reports(tmp_path, RESULTS, card, {"model": "m-1", "judge_model": "j-1"})
    lines = (tmp_path / "results.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 6 and json.loads(lines[1])["key"] == "a:hi"
    assert json.loads((tmp_path / "scorecard.json").read_text())["overall"]["pass"] == 3
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "m-1" in md and "60.0%" in md
    assert "a:hi" in md and "must_1" in md and "no doctor mentioned" in md
    assert "NOT VALIDATED" in md
    assert "not medical advice" in md.lower()
