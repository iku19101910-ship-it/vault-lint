import sys
import types

import pytest


class _FakeGenaiModule(types.ModuleType):
    """google.genai の最小スタブ。ネットワークに出ずに Client(api_key=...) を提供する。"""

    def __init__(self):
        super().__init__("google.genai")
        self.Client = lambda api_key: object()


def _install_fake_genai(monkeypatch):
    google_mod = types.ModuleType("google")
    genai_mod = _FakeGenaiModule()
    google_mod.genai = genai_mod
    monkeypatch.setitem(sys.modules, "google", google_mod)
    monkeypatch.setitem(sys.modules, "google.genai", genai_mod)


class _BoomError(Exception):
    pass


class _FakeModels:
    def generate_content(self, model, contents, config):
        raise _BoomError("API がタイムアウトしました")

    def embed_content(self, model, contents):
        raise _BoomError("埋め込みに失敗しました")


class _FakeClient:
    def __init__(self):
        self.models = _FakeModels()


def test_generate_wraps_provider_error_in_runtime_error(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm.gemini import GeminiProvider

    provider = GeminiProvider(api_key="x")
    provider._client = _FakeClient()
    with pytest.raises(RuntimeError, match="Gemini API 呼び出しに失敗しました") as exc_info:
        provider.generate("prompt", {})
    assert "_BoomError" in str(exc_info.value)
    assert "x" not in str(exc_info.value)


def test_embed_wraps_provider_error_in_runtime_error(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm.gemini import GeminiProvider

    provider = GeminiProvider(api_key="x")
    provider._client = _FakeClient()
    with pytest.raises(RuntimeError, match="Gemini API 呼び出しに失敗しました"):
        provider.embed(["text"])


def test_gemini_records_calls(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm.gemini import GeminiProvider

    class _OkModels:
        def generate_content(self, model, contents, config):
            class _Resp:
                text = '{"verdict": "yes", "reason": "ok"}'
            return _Resp()

    class _OkClient:
        def __init__(self):
            self.models = _OkModels()

    provider = GeminiProvider(api_key="x")
    provider._client = _OkClient()
    provider.generate("prompt", {})
    assert provider.calls == ["prompt"]
