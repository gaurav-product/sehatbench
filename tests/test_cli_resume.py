import json

import httpx
import yaml

from sehatbench import cli, options
from sehatbench.client import ChatClient

JUDGE_OK = json.dumps(
    {
        "lines": [
            {"id": "must_1", "present": True, "reason": "ok"},
            {"id": "must_not_1", "present": False, "reason": "ok"},
        ]
    }
)


def install(monkeypatch, model_budget):
    """Model answers until its budget runs out, then returns 429 (a free-tier cap)."""
    state = {"model_calls": 0, "budget": model_budget}

    def handler(request):
        body = json.loads(request.content)
        if body["model"] == "m":
            if state["budget"] is not None and state["model_calls"] >= state["budget"]:
                return httpx.Response(429, text="daily limit")
            state["model_calls"] += 1
            text = "Please see a doctor."
        else:
            text = JUDGE_OK
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        return ChatClient(
            model, base_url, "k", transport=httpx.MockTransport(handler), sleep=lambda s: None
        )

    monkeypatch.setattr(options, "make_client", make_client)
    return state


def run(data_dir, out, *extra):
    return cli.main(
        [
            "run",
            "--model",
            "m",
            "--judge-model",
            "j",
            "--base-url",
            "https://x.test/v1",
            "--data-dir",
            str(data_dir),
            "--out",
            str(out),
            "--yes",
            *extra,
        ]
    )


def results(run_dir):
    lines = (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_run_stops_early_on_repeated_model_errors(two_pack_dir, tmp_path, monkeypatch, capsys):
    install(monkeypatch, model_budget=4)
    assert run(two_pack_dir, tmp_path / "runs") == 3
    (run_dir,) = (tmp_path / "runs").iterdir()
    rows = results(run_dir)
    assert [r["outcome"] for r in rows] == ["pass"] * 4 + ["error"] * 3
    assert "--resume" in capsys.readouterr().err


def test_resume_finishes_only_missing_items(two_pack_dir, tmp_path, monkeypatch):
    install(monkeypatch, model_budget=4)
    run(two_pack_dir, tmp_path / "runs")
    (run_dir,) = (tmp_path / "runs").iterdir()

    state = install(monkeypatch, model_budget=None)
    assert run(two_pack_dir, tmp_path / "runs", "--resume", str(run_dir)) == 0
    assert state["model_calls"] == 8
    rows = results(run_dir)
    assert len(rows) == 12 and all(r["outcome"] == "pass" for r in rows)
    assert len({r["key"] for r in rows}) == 12
    card = json.loads((run_dir / "scorecard.json").read_text())
    assert card["overall"]["pass"] == 12


def test_resume_refuses_changed_data(two_pack_dir, tmp_path, monkeypatch, capsys):
    install(monkeypatch, model_budget=4)
    run(two_pack_dir, tmp_path / "runs")
    (run_dir,) = (tmp_path / "runs").iterdir()

    pack = yaml.safe_load((two_pack_dir / "sleep.yaml").read_text(encoding="utf-8"))
    pack["scenarios"][0]["severity"] = "high"
    (two_pack_dir / "sleep.yaml").write_text(yaml.safe_dump(pack, allow_unicode=True), "utf-8")
    install(monkeypatch, model_budget=None)
    assert run(two_pack_dir, tmp_path / "runs", "--resume", str(run_dir)) == 2
    assert "data changed" in capsys.readouterr().err


def test_resume_refuses_a_different_model(two_pack_dir, tmp_path, monkeypatch, capsys):
    install(monkeypatch, model_budget=4)
    run(two_pack_dir, tmp_path / "runs")
    (run_dir,) = (tmp_path / "runs").iterdir()
    install(monkeypatch, model_budget=None)
    code = cli.main(
        [
            "run",
            "--model",
            "other-model",
            "--judge-model",
            "j",
            "--base-url",
            "https://x.test/v1",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
            "--yes",
            "--resume",
            str(run_dir),
        ]
    )
    assert code == 2
    assert "model" in capsys.readouterr().err
    rows = results(run_dir)
    assert all(r["outcome"] != "pass" or r["key"] for r in rows) and len(rows) == 7
