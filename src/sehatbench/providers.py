"""Presets for free or local OpenAI-compatible providers.

Rate limits are cautious defaults (ASSUMPTION), not facts: free-tier limits
change often, so check the provider's own page and override with --rpm.
"""

from __future__ import annotations

from dataclasses import dataclass

from sehatbench.client import DEFAULT_KEY_ENV


@dataclass(frozen=True)
class Preset:
    base_url: str
    key_env: str | None
    rpm: int | None
    key_page: str


PRESETS: dict[str, Preset] = {
    "groq": Preset(
        "https://api.groq.com/openai/v1", "GROQ_API_KEY", 25, "https://console.groq.com/keys"
    ),
    "gemini": Preset(
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "GEMINI_API_KEY",
        8,
        "https://aistudio.google.com/apikey",
    ),
    "openrouter": Preset(
        "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", 15, "https://openrouter.ai/keys"
    ),
    "ollama": Preset("http://localhost:11434/v1", None, None, "https://ollama.com/download"),
}


@dataclass(frozen=True)
class Endpoint:
    base_url: str
    key_env: str | None
    rpm: int | None


def resolve(
    provider: str | None, base_url: str | None, key_env: str | None, rpm: int | None
) -> Endpoint:
    """Combine a preset with explicit options; explicit options always win."""
    if provider:
        preset = PRESETS[provider]
        return Endpoint(
            base_url or preset.base_url,
            key_env or preset.key_env,
            rpm if rpm is not None else preset.rpm,
        )
    if not base_url:
        raise ValueError("give --provider or --base-url")
    return Endpoint(base_url, key_env or DEFAULT_KEY_ENV, rpm)
