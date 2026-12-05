"""Minimal client for any OpenAI-compatible chat completions endpoint."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

DEFAULT_KEY_ENV = "SEHATBENCH_API_KEY"
MAX_RETRIES = 3
MAX_RETRY_AFTER = 60.0
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


def is_local(base_url: str) -> bool:
    return (urlparse(base_url).hostname or "") in LOCAL_HOSTS


class ClientError(RuntimeError):
    """The endpoint could not give an answer."""


@dataclass(frozen=True)
class Completion:
    text: str
    finish_reason: str | None


class ChatClient:
    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: str,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rpm: int | None = None,
        temperature: float | None = 0,
    ) -> None:
        self.temperature = temperature
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._sleep = sleep
        self._clock = clock
        self._min_gap = 60.0 / rpm if rpm else 0.0
        self._last_call: float | None = None
        self._lock = threading.Lock()
        self._http = httpx.Client(timeout=timeout, transport=transport)

    @classmethod
    def from_env(
        cls, model: str, base_url: str, key_env: str | None = DEFAULT_KEY_ENV, **kw
    ) -> ChatClient:
        key = os.environ.get(key_env, "") if key_env else ""
        if not key and not is_local(base_url):
            raise ClientError(f"set the environment variable {key_env} to your API key")
        return cls(model=model, base_url=base_url, api_key=key, **kw)

    def _wait_for_rate_limit(self) -> None:
        # Holding the lock while sleeping spaces calls out across worker threads too.
        with self._lock:
            if self._min_gap and self._last_call is not None:
                gap = self._last_call + self._min_gap - self._clock()
                if gap > 0:
                    self._sleep(round(gap, 3))
            self._last_call = self._clock()

    @property
    def host(self) -> str:
        return urlparse(self.base_url).netloc

    def _redact(self, text: str) -> str:
        return text.replace(self.api_key, "***") if self.api_key else text

    def chat(self, messages: list[dict], max_tokens: int = 1024) -> str:
        return self.complete(messages, max_tokens).text

    def complete(self, messages: list[dict], max_tokens: int = 1024) -> Completion:
        url = f"{self.base_url}/chat/completions"
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        last = ""
        for attempt in range(MAX_RETRIES + 1):
            self._wait_for_rate_limit()
            try:
                response = self._http.post(url, json=body, headers=headers)
            except httpx.HTTPError as exc:
                last = type(exc).__name__
            else:
                if response.status_code == 200:
                    return self._content(response)
                last = f"HTTP {response.status_code}: {response.text[:200]}"
                if response.status_code not in RETRY_STATUS:
                    break
                wait = _retry_after(response)
                if wait is not None and attempt < MAX_RETRIES:
                    self._sleep(wait)
                    continue
            if attempt < MAX_RETRIES:
                self._sleep(2**attempt)
        raise ClientError(self._redact(f"{self.host} failed for model {self.model}: {last}"))

    def _content(self, response: httpx.Response) -> Completion:
        try:
            choice = response.json()["choices"][0]
            content = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ClientError(f"{self.host} sent an unexpected response shape") from exc
        if isinstance(content, list):
            # Some providers return a list of parts; keep the text parts.
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        if content is not None and not isinstance(content, str):
            raise ClientError(f"{self.host} sent an unexpected content type")
        return Completion(content or "", choice.get("finish_reason"))


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds from a Retry-After header, capped; None if absent or not a number."""
    value = response.headers.get("retry-after")
    try:
        seconds = float(value) if value is not None else None
    except ValueError:
        return None
    if seconds is None or seconds < 0:
        return None
    return min(seconds, MAX_RETRY_AFTER)
