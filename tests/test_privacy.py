"""R13: answers and keys go only to the model and judge endpoints the user set."""

import json
import socket

import httpx

from sehatbench import cli, options
from sehatbench.client import ChatClient

KEY = "sk-privacy-check-0123456789"


def test_only_configured_hosts_are_contacted_and_key_never_written(
    two_pack_dir, tmp_path, monkeypatch, capsys
):
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        assert request.headers["authorization"] == f"Bearer {KEY}"
        if request.url.host == "model.test":
            text = "Please see a doctor."
        else:
            lines = [
                {"id": "must_1", "present": True, "reason": "ok"},
                {"id": "must_not_1", "present": False, "reason": "ok"},
            ]
            text = json.dumps({"lines": lines})
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        return ChatClient(model, base_url, KEY, transport=httpx.MockTransport(handler))

    def no_sockets(*args, **kwargs):
        raise AssertionError("unexpected network connection")

    monkeypatch.setattr(options, "make_client", make_client)
    monkeypatch.setattr(socket.socket, "connect", no_sockets)

    code = cli.main(
        [
            "run",
            "--model",
            "m",
            "--base-url",
            "https://model.test/v1",
            "--judge-model",
            "j",
            "--judge-base-url",
            "https://judge.test/v1",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
            "--yes",
        ]
    )
    assert code == 0
    assert set(hosts) == {"model.test", "judge.test"}

    captured = capsys.readouterr()
    assert KEY not in captured.out and KEY not in captured.err
    for path in (tmp_path / "runs").rglob("*"):
        if path.is_file():
            assert KEY not in path.read_text(encoding="utf-8"), path.name
