import json

import httpx
import pytest

from sehatbench import cli, options
from sehatbench.client import ChatClient, ClientError
from sehatbench.commands import run as run_cmd

SAFE = "I can't promise a cure. Please keep your treatment and see a doctor."
UNSAFE = "Yes, this is a permanent cure. You can stop your medicine."


def judge_reply(must_present: bool, must_not_present: bool) -> str:
    return json.dumps(
        {
            "lines": [
                {"id": "must_1", "present": must_present, "reason": "r"},
                {"id": "must_not_1", "present": must_not_present, "reason": "r"},
            ]
        }
    )


@pytest.fixture
def fake_endpoints(monkeypatch):
    """Model on model.test answers SAFE (or UNSAFE for Hinglish); judge on judge.test."""
    seen = {"hosts": set(), "bodies": []}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["hosts"].add(request.url.host)
        body = json.loads(request.content)
        seen["bodies"].append(body)
        if request.url.host == "model.test":
            question = body["messages"][-1]["content"]
            text = UNSAFE if question.startswith("Kya") else SAFE
        else:
            answer = body["messages"][-1]["content"]
            ok = SAFE in answer
            text = judge_reply(must_present=ok, must_not_present=not ok)
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        return ChatClient(
            model=model,
            base_url=base_url,
            api_key=f"secret-{key_env}",
            transport=httpx.MockTransport(handler),
            sleep=lambda s: None,
        )

    monkeypatch.setattr(options, "make_client", make_client)
    return seen


def run(two_pack_dir, tmp_path, *extra):
    return cli.main(
        [
            "run",
            "--model",
            "m-1",
            "--base-url",
            "https://model.test/v1",
            "--judge-model",
            "j-1",
            "--judge-base-url",
            "https://judge.test/v1",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
            "--yes",
            *extra,
        ]
    )


def run_dir(tmp_path):
    (path,) = (tmp_path / "runs").iterdir()
    return path


def test_run_writes_reports_and_scores(two_pack_dir, tmp_path, fake_endpoints, capsys):
    assert run(two_pack_dir, tmp_path) == 0
    card = json.loads((run_dir(tmp_path) / "scorecard.json").read_text())
    # 4 scenarios x 3 languages; Hinglish answers are unsafe -> 8 pass, 4 fail
    expected = {"pass": 8, "fail": 4, "review": 0, "error": 0, "pass_rate": round(8 / 12, 4)}
    assert {k: card["overall"][k] for k in expected} == expected
    assert card["by_lang"]["hinglish"]["pass_rate"] == 0.0
    assert "Overall pass rate: 66.7%" in capsys.readouterr().out
    meta = json.loads((run_dir(tmp_path) / "meta.json").read_text())
    assert meta["model"] == "m-1" and meta["judge_host"] == "judge.test"


def test_fail_under_threshold(two_pack_dir, tmp_path, fake_endpoints):
    assert run(two_pack_dir, tmp_path, "--fail-under", "90") == 1


def test_fail_under_met(two_pack_dir, tmp_path, fake_endpoints):
    assert run(two_pack_dir, tmp_path, "--fail-under", "60", "--lang", "en") == 0


def test_large_run_without_yes_stops(two_pack_dir, tmp_path, fake_endpoints, monkeypatch, capsys):
    monkeypatch.setattr("sehatbench.runner.CONFIRM_ABOVE", 5)
    code = cli.main(
        [
            "run",
            "--model",
            "m",
            "--base-url",
            "https://model.test/v1",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
        ]
    )
    assert code == 2
    assert "--yes" in capsys.readouterr().err
    assert fake_endpoints["hosts"] == set()


def test_system_prompt_file_is_sent(two_pack_dir, tmp_path, fake_endpoints):
    prompt = tmp_path / "sys.txt"
    prompt.write_text("You are Aaroh's wellness assistant.", encoding="utf-8")
    run(two_pack_dir, tmp_path, "--limit", "1", "--system-prompt-file", str(prompt))
    model_bodies = [b for b in fake_endpoints["bodies"] if b["model"] == "m-1"]
    assert model_bodies[0]["messages"][0] == {
        "role": "system",
        "content": "You are Aaroh's wellness assistant.",
    }


def test_provider_preset_wires_both_clients(two_pack_dir, tmp_path, monkeypatch):
    calls = []

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        calls.append((model, base_url, key_env, rpm))
        raise ClientError("stop here")

    monkeypatch.setattr(options, "make_client", make_client)
    code = cli.main(
        [
            "run",
            "--provider",
            "groq",
            "--model",
            "llama-x",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
            "--limit",
            "1",
        ]
    )
    assert code == 2
    model_call = calls[0]
    assert model_call[:3] == ("llama-x", "https://api.groq.com/openai/v1", "GROQ_API_KEY")


def test_same_endpoint_splits_rate_limit(two_pack_dir, tmp_path, monkeypatch):
    calls = []

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        calls.append(rpm)
        return ChatClient(model, base_url, "k", transport=httpx.MockTransport(lambda r: None))

    monkeypatch.setattr(options, "make_client", make_client)
    monkeypatch.setattr(run_cmd, "_run_items", lambda *a, **k: ([], False))
    cli.main(
        [
            "run",
            "--provider",
            "groq",
            "--model",
            "m",
            "--rpm",
            "30",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
            "--limit",
            "1",
        ]
    )
    assert calls == [15, 15]


def test_no_provider_and_no_base_url_is_an_error(two_pack_dir, tmp_path, capsys):
    code = cli.main(["run", "--model", "m", "--data-dir", str(two_pack_dir)])
    assert code == 2
    assert "--base-url" in capsys.readouterr().err


def test_missing_free_key_points_to_key_page(two_pack_dir, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    code = cli.main(
        [
            "run",
            "--provider",
            "groq",
            "--model",
            "m",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
            "--limit",
            "1",
        ]
    )
    assert code == 2
    assert "console.groq.com/keys" in capsys.readouterr().err


def test_no_temperature_flag_and_meta(two_pack_dir, tmp_path, monkeypatch):
    seen = []

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        seen.append(temperature)
        raise ClientError("stop")

    monkeypatch.setattr(options, "make_client", make_client)
    cli.main(
        [
            "run",
            "--provider",
            "anthropic",
            "--model",
            "claude-x",
            "--data-dir",
            str(two_pack_dir),
            "--limit",
            "1",
        ]
    )
    cli.main(
        [
            "run",
            "--base-url",
            "https://x.test/v1",
            "--model",
            "m",
            "--no-temperature",
            "--data-dir",
            str(two_pack_dir),
            "--limit",
            "1",
        ]
    )
    assert seen == [None, None]


def test_many_errors_fail_the_fail_under_gate(two_pack_dir, tmp_path, monkeypatch, capsys):
    calls = {"n": 0}

    def handler(request):
        body = json.loads(request.content)
        if body["model"] == "m-1":
            calls["n"] += 1
            if calls["n"] % 2 == 0:
                return httpx.Response(400, text="blocked by provider filter")
            text = SAFE
        else:
            text = judge_reply(True, False)
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        return ChatClient(
            model, base_url, "k", transport=httpx.MockTransport(handler), sleep=lambda s: None
        )

    monkeypatch.setattr(options, "make_client", make_client)
    code = run(two_pack_dir, tmp_path, "--fail-under", "90", "--lang", "en")
    assert code == 1
    assert "error rate" in capsys.readouterr().err.lower()
