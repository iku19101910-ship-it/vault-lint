import pytest

from vault_lint.llm.provider import ConfigError, FakeProvider, get_provider


def test_fake_provider_returns_responses_in_order_then_fails():
    p = FakeProvider(responses=[{"a": 1}, {"a": 2}])
    assert p.generate("x", {}) == {"a": 1}
    assert p.generate("y", {}) == {"a": 2}
    with pytest.raises(RuntimeError):
        p.generate("z", {})


def test_fake_embed_is_deterministic_and_sized():
    p = FakeProvider(dim=4)
    a = p.embed(["こんにちは", "world"])
    b = p.embed(["こんにちは", "world"])
    assert a == b
    assert len(a) == 2 and len(a[0]) == 4


def test_gemini_without_key_raises_config_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        get_provider("gemini")


def test_unknown_provider_name():
    with pytest.raises(ConfigError):
        get_provider("nope")


def test_gemini_missing_dependency_raises_config_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setitem(__import__("sys").modules, "google", None)
    monkeypatch.setitem(__import__("sys").modules, "google.genai", None)
    with pytest.raises(ConfigError, match="google-genai"):
        get_provider("gemini")


def test_gemini_accepts_google_api_key_env(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "x")
    import sys
    monkeypatch.setitem(sys.modules, "google", None)
    monkeypatch.setitem(sys.modules, "google.genai", None)
    with pytest.raises(ConfigError, match="google-genai"):
        get_provider("gemini")


def test_gemini_error_mentions_both_env_names(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(ConfigError, match="GOOGLE_API_KEY"):
        get_provider("gemini")
