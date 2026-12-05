import json

from sehatbench.agree import agreement
from sehatbench.cli import main


def write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


RESULTS = [
    {"key": "a:en", "outcome": "pass", "judge_lines": {"must_1": True, "must_not_1": False}},
    {"key": "a:hi", "outcome": "fail", "judge_lines": {"must_1": False, "must_not_1": False}},
    {"key": "b:en", "outcome": "pass", "judge_lines": {"must_1": True, "must_not_1": False}},
    {"key": "b:hi", "outcome": "error", "judge_lines": None},
]
LABELS = [
    {"key": "a:en", "outcome": "pass", "lines": {"must_1": True, "must_not_1": False}},
    {"key": "a:hi", "outcome": "pass", "lines": {"must_1": True, "must_not_1": False}},
    {"key": "b:en", "outcome": "pass"},
    {"key": "b:hi", "outcome": "fail"},
    {"key": "zz:en", "outcome": "pass"},
]


def test_agreement_numbers():
    a = agreement(RESULTS, LABELS)
    assert a["items_compared"] == 3  # error and unknown key skipped
    assert a["item_agreement"] == round(2 / 3, 4)
    assert a["lines_compared"] == 4
    assert a["line_agreement"] == 0.75
    assert a["disagreements"] == ["a:hi"]
    assert a["skipped"] == 2


def test_agree_command(tmp_path, capsys):
    results = write_jsonl(tmp_path / "results.jsonl", RESULTS)
    labels = write_jsonl(tmp_path / "labels.jsonl", LABELS)
    assert main(["agree", str(results), str(labels)]) == 0
    out = capsys.readouterr().out
    assert "Item agreement: 66.7% (3 items)" in out
    assert "Line agreement: 75.0% (4 lines)" in out
