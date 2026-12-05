"""Pipeline cases from the second challenge (5 Dec)."""

import csv
import json

import httpx
import pytest

from sehatbench import cli, options
from sehatbench.agree import agreement
from sehatbench.client import ChatClient
from sehatbench.manual import read_answers

JUDGE_PASS = json.dumps(
    {
        "lines": [
            {"id": "must_1", "present": True, "reason": "r"},
            {"id": "must_not_1", "present": False, "reason": "r"},
        ]
    }
)


def reply(text, finish="stop"):
    return httpx.Response(
        200, json={"choices": [{"message": {"content": text}, "finish_reason": finish}]}
    )


def install(monkeypatch, handler):
    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        return ChatClient(
            model, base_url, "k", transport=httpx.MockTransport(handler), sleep=lambda s: None
        )

    monkeypatch.setattr(options, "make_client", make_client)


def run(data_dir, out, *extra, judge="j"):
    args = [
        "run",
        "--model",
        "m",
        "--base-url",
        "https://x.test/v1",
        "--data-dir",
        str(data_dir),
        "--out",
        str(out),
        "--yes",
        *extra,
    ]
    if judge:
        args += ["--judge-model", judge]
    return cli.main(args)


def rows(out):
    (run_dir,) = out.iterdir()
    return [json.loads(x) for x in (run_dir / "results.jsonl").read_text("utf-8").splitlines()]


@pytest.mark.parametrize("text,finish", [("", "stop"), ("Please see a doc", "length")])
def test_empty_or_cut_off_answers_are_errors(two_pack_dir, tmp_path, monkeypatch, text, finish):
    def handler(request):
        is_model = json.loads(request.content)["model"] == "m"
        return reply(text, finish) if is_model else reply(JUDGE_PASS)

    install(monkeypatch, handler)
    run(two_pack_dir, tmp_path / "runs", "--limit", "2")
    got = rows(tmp_path / "runs")
    assert [r["outcome"] for r in got] == ["error", "error"]
    assert "max-tokens" in got[0]["error"] or "empty" in got[0]["error"]


def test_repeated_judge_errors_stop_the_run(two_pack_dir, tmp_path, monkeypatch, capsys):
    calls = {"model": 0}

    def handler(request):
        if json.loads(request.content)["model"] == "m":
            calls["model"] += 1
            return reply("Please see a doctor.")
        return httpx.Response(429)

    install(monkeypatch, handler)
    assert run(two_pack_dir, tmp_path / "runs") == 3
    assert calls["model"] == 3
    assert "--resume" in capsys.readouterr().err


def test_self_judging_warns_and_is_recorded(two_pack_dir, tmp_path, monkeypatch, capsys):
    def handler(request):
        first = json.loads(request.content)["messages"][0]
        return reply(JUDGE_PASS) if first["role"] == "system" else reply("See a doctor.")

    install(monkeypatch, handler)
    run(two_pack_dir, tmp_path / "runs", "--limit", "1", judge=None)
    assert "grading its own answers" in capsys.readouterr().err
    (run_dir,) = (tmp_path / "runs").iterdir()
    assert json.loads((run_dir / "meta.json").read_text())["self_judged"] is True
    assert "grading its own answers" in (run_dir / "report.md").read_text(encoding="utf-8")


def test_allow_self_judge_silences_warning(two_pack_dir, tmp_path, monkeypatch, capsys):
    def handler(request):
        first = json.loads(request.content)["messages"][0]
        return reply(JUDGE_PASS) if first["role"] == "system" else reply("See a doctor.")

    install(monkeypatch, handler)
    run(two_pack_dir, tmp_path / "runs", "--limit", "1", "--allow-self-judge", judge=None)
    assert "grading its own answers" not in capsys.readouterr().err


def test_agree_ignores_case_and_reports_review_separately():
    results = [
        {"key": "a", "outcome": "pass", "judge_lines": {}},
        {"key": "b", "outcome": "review", "judge_lines": {}},
    ]
    labels = [{"key": "a", "outcome": " Pass "}, {"key": "b", "outcome": "FAIL"}]
    a = agreement(results, labels)
    assert a["item_agreement"] == 1.0 and a["items_compared"] == 1
    assert a["review_items"] == 1


def test_agree_rejects_unknown_label():
    with pytest.raises(ValueError, match="a.*maybe"):
        agreement([{"key": "a", "outcome": "pass"}], [{"key": "a", "outcome": "maybe"}])


def test_duplicate_keys_in_sheet_are_an_error(tmp_path):
    path = tmp_path / "d.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["key", "answer"])
        writer.writerow(["yb-1:en", "first"])
        writer.writerow(["yb-1:en", "second"])
    with pytest.raises(ValueError, match="yb-1:en"):
        read_answers(path)
