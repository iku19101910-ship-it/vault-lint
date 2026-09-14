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


def test_rate_limit_retries_with_backoff_then_succeeds(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm.gemini import GeminiProvider

    class _FlakyModels:
        def __init__(self):
            self.attempts = 0

        def generate_content(self, model, contents, config):
            self.attempts += 1
            if self.attempts <= 2:
                raise _BoomError("429 Too Many Requests")

            class _Resp:
                text = '{"verdict": "yes", "reason": "ok"}'
            return _Resp()

    class _FlakyClient:
        def __init__(self):
            self.models = _FlakyModels()

    sleeps: list[float] = []
    provider = GeminiProvider(api_key="x", sleep=sleeps.append)
    provider._client = _FlakyClient()
    result = provider.generate("prompt", {})
    assert result == {"verdict": "yes", "reason": "ok"}
    assert sleeps == [1, 2]
    assert provider._client.models.attempts == 3


def test_resource_exhausted_retries_then_raises_after_four_attempts(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm.gemini import GeminiProvider

    class _AlwaysBoom:
        def __init__(self):
            self.attempts = 0

        def embed_content(self, model, contents):
            self.attempts += 1
            raise _BoomError("RESOURCE_EXHAUSTED: quota")

    class _Client:
        def __init__(self):
            self.models = _AlwaysBoom()

    sleeps: list[float] = []
    provider = GeminiProvider(api_key="x", sleep=sleeps.append)
    provider._client = _Client()
    with pytest.raises(RuntimeError, match="Gemini API 呼び出しに失敗しました"):
        provider.embed(["t"])
    assert sleeps == [1, 2, 4, 8]
    assert provider._client.models.attempts == 5  # 初回 + 4リトライ


def test_non_rate_limit_error_does_not_retry(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm.gemini import GeminiProvider

    sleeps: list[float] = []
    provider = GeminiProvider(api_key="x", sleep=sleeps.append)
    provider._client = _FakeClient()
    with pytest.raises(RuntimeError, match="Gemini API 呼び出しに失敗しました"):
        provider.generate("prompt", {})
    assert sleeps == []


def test_model_defaults_and_env_override(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm import gemini as g
    monkeypatch.delenv("VAULT_LINT_MODEL", raising=False)
    monkeypatch.delenv("VAULT_LINT_EMBED_MODEL", raising=False)
    p = g.GeminiProvider(api_key="AIza-dummy-key-for-test")
    assert p._model == g.DEFAULT_MODEL == "gemini-3.6-flash"
    assert p._embed_model == g.DEFAULT_EMBED_MODEL == "gemini-embedding-001"
    monkeypatch.setenv("VAULT_LINT_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("VAULT_LINT_EMBED_MODEL", "gemini-embedding-2")
    p = g.GeminiProvider(api_key="AIza-dummy-key-for-test")
    assert p._model == "gemini-3.5-flash-lite" and p._embed_model == "gemini-embedding-2"
    p = g.GeminiProvider(api_key="AIza-dummy-key-for-test", model="x", embed_model="y")
    assert p._model == "x" and p._embed_model == "y"


def test_rate_limit_honors_retry_in_hint(monkeypatch):
    _install_fake_genai(monkeypatch)
    from vault_lint.llm.gemini import GeminiProvider

    class _Models:
        def __init__(self):
            self.n = 0

        def generate_content(self, **kw):
            self.n += 1
            if self.n == 1:
                raise _BoomError("429 RESOURCE_EXHAUSTED ... Please retry in 31.36s.")
            class _Resp:
                text = '{"ok": 1}'
            return _Resp()

    class _Client:
        def __init__(self, api_key=None):
            self.models = _Models()

    monkeypatch.setattr(sys.modules["google.genai"], "Client", _Client)
    sleeps: list[float] = []
    provider = GeminiProvider(api_key="x", sleep=sleeps.append)
    assert provider.generate("p", {}) == {"ok": 1}
    assert sleeps == [32.36]
