from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable

from vault_lint.llm.provider import ConfigError

_RETRY_DELAYS = (1, 2, 4, 8)
_RETRY_IN_RE = re.compile(r"retry in ([0-9.]+)s", re.IGNORECASE)
_MAX_RETRY_WAIT = 70.0
DEFAULT_MODEL = "gemini-3.6-flash"
DEFAULT_EMBED_MODEL = "gemini-embedding-001"


class GeminiProvider:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        embed_model: str | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise ConfigError("環境変数 GEMINI_API_KEY（または GOOGLE_API_KEY）が設定されていません")
        from google import genai  # 遅延importで、キー無しでも他機能を使えるようにする
        self._client = genai.Client(api_key=key)
        # 環境変数で切り替え可能（無料枠の日次上限を避けて lite モデルに逃がす用途など）
        self._model = model or os.environ.get("VAULT_LINT_MODEL") or DEFAULT_MODEL
        self._embed_model = embed_model or os.environ.get("VAULT_LINT_EMBED_MODEL") or DEFAULT_EMBED_MODEL
        self._sleep = sleep
        self.calls: list[str] = []

    def _call_with_retry(self, fn: Callable[[], object]) -> object:
        last_exc: Exception | None = None
        for attempt in range(len(_RETRY_DELAYS) + 1):
            try:
                return fn()
            except Exception as e:
                last_exc = e
                text = str(e)
                is_rate_limited = "429" in text or "RESOURCE_EXHAUSTED" in text
                if is_rate_limited and attempt < len(_RETRY_DELAYS):
                    delay = float(_RETRY_DELAYS[attempt])
                    m = _RETRY_IN_RE.search(text)  # API が「retry in Ns」を返したらそれに従う
                    if m:
                        delay = min(max(delay, float(m.group(1)) + 1.0), _MAX_RETRY_WAIT)
                    self._sleep(delay)
                    continue
                raise RuntimeError(f"Gemini API 呼び出しに失敗しました: {type(e).__name__}: {e}") from e
        raise RuntimeError(f"Gemini API 呼び出しに失敗しました: {type(last_exc).__name__}: {last_exc}") from last_exc

    def generate(self, prompt: str, schema: dict) -> dict:
        self.calls.append(prompt)
        resp = self._call_with_retry(lambda: self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config={"response_mime_type": "application/json", "response_schema": schema},
        ))
        try:
            return json.loads(resp.text)
        except (TypeError, json.JSONDecodeError) as e:
            raise ValueError(f"Gemini の応答が JSON ではありません: {resp.text!r}") from e

    def embed(self, texts: list[str]) -> list[list[float]]:
        resp = self._call_with_retry(
            lambda: self._client.models.embed_content(model=self._embed_model, contents=texts)
        )
        return [list(e.values) for e in resp.embeddings]
