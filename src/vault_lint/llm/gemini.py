from __future__ import annotations

import json
import os

from vault_lint.llm.provider import ConfigError


class GeminiProvider:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-2.5-flash",
        embed_model: str = "gemini-embedding-001",
    ) -> None:
        key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise ConfigError("環境変数 GEMINI_API_KEY（または GOOGLE_API_KEY）が設定されていません")
        from google import genai  # 遅延importで、キー無しでも他機能を使えるようにする
        self._client = genai.Client(api_key=key)
        self._model = model
        self._embed_model = embed_model
        self.calls: list[str] = []

    def generate(self, prompt: str, schema: dict) -> dict:
        self.calls.append(prompt)
        try:
            resp = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config={"response_mime_type": "application/json", "response_schema": schema},
            )
        except Exception as e:
            raise RuntimeError(f"Gemini API 呼び出しに失敗しました: {type(e).__name__}: {e}") from e
        try:
            return json.loads(resp.text)
        except (TypeError, json.JSONDecodeError) as e:
            raise ValueError(f"Gemini の応答が JSON ではありません: {resp.text!r}") from e

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            resp = self._client.models.embed_content(model=self._embed_model, contents=texts)
        except Exception as e:
            raise RuntimeError(f"Gemini API 呼び出しに失敗しました: {type(e).__name__}: {e}") from e
        return [list(e.values) for e in resp.embeddings]
