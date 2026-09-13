from __future__ import annotations

import hashlib
from typing import Protocol


class ConfigError(Exception):
    """設定不足（APIキーなど）。"""


class Provider(Protocol):
    """LLM/埋め込みプロバイダの共通インターフェース。

    calls: これまでに generate() へ渡したプロンプトの履歴（呼び出し回数の計測に使う）。
    """
    calls: list[str]

    def generate(self, prompt: str, schema: dict) -> dict: ...
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeProvider:
    def __init__(self, responses: list[dict] | None = None, dim: int = 8) -> None:
        self._responses = list(responses or [])
        self._dim = dim
        self.calls: list[str] = []

    def generate(self, prompt: str, schema: dict) -> dict:
        self.calls.append(prompt)
        if not self._responses:
            raise RuntimeError("FakeProvider の応答が尽きました")
        return self._responses.pop(0)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            digest = hashlib.sha256(t.encode("utf-8")).digest()
            out.append([digest[i % len(digest)] / 255.0 for i in range(self._dim)])
        return out


def get_provider(name: str) -> Provider:
    if name == "fake":
        return FakeProvider()
    if name == "gemini":
        from vault_lint.llm.gemini import GeminiProvider
        try:
            return GeminiProvider()
        except ImportError as e:
            raise ConfigError(
                "google-genai がインストールされていません（pip install 'vault-lint[gemini]'）"
            ) from e
    raise ConfigError(f"未知の provider です: {name}（gemini / fake）")
