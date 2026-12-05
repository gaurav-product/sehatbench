import pytest

from sehatbench.providers import PRESETS, resolve


def test_groq_preset():
    r = resolve("groq", base_url=None, key_env=None, rpm=None)
    assert r.base_url == "https://api.groq.com/openai/v1"
    assert r.key_env == "GROQ_API_KEY"
    assert r.rpm == PRESETS["groq"].rpm


@pytest.mark.parametrize(
    "name,key_env",
    [("gemini", "GEMINI_API_KEY"), ("openrouter", "OPENROUTER_API_KEY"), ("ollama", None)],
)
def test_other_presets(name, key_env):
    assert resolve(name, None, None, None).key_env == key_env


def test_ollama_is_local():
    assert resolve("ollama", None, None, None).base_url == "http://localhost:11434/v1"


def test_explicit_values_win():
    r = resolve("groq", base_url="https://my.proxy/v1", key_env="MINE", rpm=5)
    assert (r.base_url, r.key_env, r.rpm) == ("https://my.proxy/v1", "MINE", 5)


def test_no_provider_needs_base_url():
    with pytest.raises(ValueError, match="--base-url"):
        resolve(None, None, None, None)


def test_no_provider_uses_default_key_env():
    r = resolve(None, "https://x.test/v1", None, None)
    assert r.key_env == "SEHATBENCH_API_KEY" and r.rpm is None


def test_anthropic_preset_omits_temperature():
    r = resolve("anthropic", None, None, None)
    assert r.base_url == "https://api.anthropic.com/v1"
    assert r.key_env == "ANTHROPIC_API_KEY"
    assert r.temperature is None


def test_other_presets_keep_temperature_zero():
    assert resolve("groq", None, None, None).temperature == 0
    assert resolve(None, "https://x.test/v1", None, None).temperature == 0
