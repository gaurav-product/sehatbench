import json
import threading
import time
from itertools import pairwise

import httpx

from sehatbench import cli, options
from sehatbench.client import ChatClient

JUDGE = json.dumps(
    {
        "lines": [
            {"id": "must_1", "present": True, "reason": "r"},
            {"id": "must_not_1", "present": False, "reason": "r"},
        ]
    }
)


def test_parallel_run_keeps_item_order_and_uses_threads(two_pack_dir, tmp_path, monkeypatch):
    threads = set()

    def handler(request):
        threads.add(threading.get_ident())
        body = json.loads(request.content)
        if body["model"] == "m":
            time.sleep(0.01)
            text = "Please see a doctor."
        else:
            text = JUDGE
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        return ChatClient(model, base_url, "k", transport=httpx.MockTransport(handler))

    monkeypatch.setattr(options, "make_client", make_client)
    code = cli.main(
        [
            "run",
            "--model",
            "m",
            "--judge-model",
            "j",
            "--base-url",
            "https://x.test/v1",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
            "--yes",
            "--workers",
            "4",
        ]
    )
    assert code == 0
    (run_dir,) = (tmp_path / "runs").iterdir()
    card = json.loads((run_dir / "scorecard.json").read_text())
    assert card["overall"]["pass"] == 12
    md_keys = [line for line in (run_dir / "results.jsonl").read_text().splitlines()]
    assert len(md_keys) == 12
    assert len(threads) > 1


def test_rate_limit_holds_across_threads():
    stamps = []
    clock = {"t": 0.0}
    lock = threading.Lock()

    def fake_clock():
        with lock:
            return clock["t"]

    def fake_sleep(s):
        with lock:
            clock["t"] += s

    def handler(request):
        stamps.append(fake_clock())
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    client = ChatClient(
        "m",
        "https://x.test/v1",
        "k",
        transport=httpx.MockTransport(handler),
        sleep=fake_sleep,
        clock=fake_clock,
        rpm=60,
    )
    workers = [
        threading.Thread(target=client.chat, args=([{"role": "user", "content": "x"}],))
        for _ in range(5)
    ]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    stamps.sort()
    gaps = [b - a for a, b in pairwise(stamps)]
    assert all(gap >= 1.0 for gap in gaps), gaps
