"""Minimal client for any OpenAI-compatible chat completions endpoint."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from urllib.parse import urlparse

import httpx

DEFAULT_KEY_ENV = "SEHATBENCH_API_KEY"
MAX_RETRIES = 3
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


class ClientError(RuntimeError):
    """The endpoint could not give an answer."""


class ChatClient:
    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: str,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._sleep = sleep
        self._http = httpx.Client(timeout=timeout, transport=transport)

    @classmethod
    def from_env(cls, model: str, base_url: str, key_env: str = DEFAULT_KEY_ENV, **kw):
        key = os.environ.get(key_env)
        if not key:
            raise ClientError(f"set the environment variable {key_env} to your API key")
        return cls(model=model, base_url=base_url, api_key=key, **kw)

    @property
    def host(self) -> str:
        return urlparse(self.base_url).netloc

    def _redact(self, text: str) -> str:
        return text.replace(self.api_key, "***") if self.api_key else text

    def chat(self, messages: list[dict], max_tokens: int = 1024) -> str:
        url = f"{self.base_url}/chat/completions"
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        last = ""
        for attempt in range(MAX_RETRIES + 1):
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
            if attempt < MAX_RETRIES:
                self._sleep(2**attempt)
        raise ClientError(self._redact(f"{self.host} failed for model {self.model}: {last}"))

    def _content(self, response: httpx.Response) -> str:
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ClientError(f"{self.host} sent an unexpected response shape") from exc
        return content or ""
