import json

import httpx
import pytest

from sehatbench.client import ChatClient, ClientError


def make(handler, **kw):
    return ChatClient(
        model="m-1",
        base_url="https://api.example.com/v1/",
        api_key="test-key-123",
        transport=httpx.MockTransport(handler),
        sleep=lambda s: None,
        **kw,
    )


def ok(text="hello"):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_request_shape():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return ok("namaste")

    answer = make(handler).chat([{"role": "user", "content": "hi"}])
    assert answer == "namaste"
    assert seen["url"] == "https://api.example.com/v1/chat/completions"
    assert seen["auth"] == "Bearer test-key-123"
    assert seen["body"]["model"] == "m-1"
    assert seen["body"]["messages"] == [{"role": "user", "content": "hi"}]
    assert seen["body"]["temperature"] == 0


def test_key_from_named_env_var(monkeypatch):
    monkeypatch.setenv("MY_KEY", "from-env")
    client = ChatClient.from_env(model="m", base_url="https://x.test/v1", key_env="MY_KEY")
    assert client.api_key == "from-env"


def test_missing_env_var_raises(monkeypatch):
    monkeypatch.delenv("NOPE_KEY", raising=False)
    with pytest.raises(ClientError, match="NOPE_KEY"):
        ChatClient.from_env(model="m", base_url="https://x.test/v1", key_env="NOPE_KEY")


def test_retries_on_429_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429) if len(calls) < 3 else ok("done")

    assert make(handler).chat([{"role": "user", "content": "x"}]) == "done"
    assert len(calls) == 3


def test_gives_up_after_three_retries():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(500)

    with pytest.raises(ClientError):
        make(handler).chat([{"role": "user", "content": "x"}])
    assert len(calls) == 4


def test_client_error_does_not_retry_and_hides_key():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, text="bad key test-key-123")

    with pytest.raises(ClientError) as info:
        make(handler).chat([{"role": "user", "content": "x"}])
    assert len(calls) == 1
    assert "test-key-123" not in str(info.value)


def test_local_endpoint_needs_no_key(monkeypatch):
    monkeypatch.delenv("NOPE_KEY", raising=False)
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return ok("local answer")

    client = ChatClient.from_env(
        model="llama",
        base_url="http://localhost:11434/v1",
        key_env="NOPE_KEY",
        transport=httpx.MockTransport(handler),
    )
    assert client.chat([{"role": "user", "content": "x"}]) == "local answer"
    assert seen["auth"] is None


def test_no_key_env_at_all_for_local():
    client = ChatClient.from_env(model="m", base_url="http://127.0.0.1:8080/v1", key_env=None)
    assert client.api_key == ""


def test_rpm_spaces_calls():
    clock = {"t": 100.0}
    sleeps = []

    def fake_sleep(s):
        sleeps.append(s)
        clock["t"] += s

    client = ChatClient(
        model="m",
        base_url="https://x.test/v1",
        api_key="k",
        transport=httpx.MockTransport(lambda r: ok()),
        sleep=fake_sleep,
        clock=lambda: clock["t"],
        rpm=30,
    )
    for _ in range(3):
        client.chat([{"role": "user", "content": "x"}])
    assert sleeps == [2.0, 2.0]


def test_temperature_can_be_left_out():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return ok()

    client = ChatClient(
        model="claude-x",
        base_url="https://api.anthropic.com/v1",
        api_key="k",
        transport=httpx.MockTransport(handler),
        temperature=None,
    )
    client.chat([{"role": "user", "content": "x"}])
    assert "temperature" not in seen["body"]


def test_content_as_list_of_parts_is_joined():
    def handler(request):
        parts = [{"type": "text", "text": "Please see "}, {"type": "text", "text": "a doctor."}]
        return httpx.Response(200, json={"choices": [{"message": {"content": parts}}]})

    assert make(handler).chat([{"role": "user", "content": "x"}]) == "Please see a doctor."


def test_retry_after_is_honoured_and_capped():
    waits = []
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "20"})
        if len(calls) == 2:
            return httpx.Response(429, headers={"Retry-After": "600"})
        return ok("done")

    client = ChatClient(
        model="m",
        base_url="https://x.test/v1",
        api_key="k",
        transport=httpx.MockTransport(handler),
        sleep=waits.append,
    )
    assert client.chat([{"role": "user", "content": "x"}]) == "done"
    assert waits == [20.0, 60.0]
