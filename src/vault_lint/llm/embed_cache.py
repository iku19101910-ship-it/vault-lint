from __future__ import annotations

import hashlib
import json
import os
import math
import sqlite3
from pathlib import Path

from vault_lint.llm.provider import Provider

CHUNK_SIZE = 100  # sqlite の変数上限（既定999）を確実に下回る単位でまとめる
# provider に一度に渡す件数。無料枠は1件ごとにリクエスト数として数えるので小さめにする（環境変数で変更可）
PROVIDER_CHUNK_SIZE = int(os.environ.get("VAULT_LINT_EMBED_CHUNK", "40"))


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class EmbedCache:
    """sqlite に埋め込みをキャッシュする。同じ (model_tag, text) を二度計算しない。"""

    def __init__(self, path: Path, provider: Provider, model_tag: str = "default") -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._provider = provider
        self._tag = model_tag
        self._conn = sqlite3.connect(self._path)
        try:
            self._conn.execute("CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector TEXT NOT NULL)")
            self._conn.commit()
        except sqlite3.Error:
            self._conn.close()
            raise
        self.misses = 0

    def _key(self, text: str) -> str:
        return hashlib.sha256(f"{self._tag}\n{text}".encode("utf-8")).hexdigest()

    @staticmethod
    def _chunks(seq: list, size: int = CHUNK_SIZE) -> list[list]:
        return [seq[i:i + size] for i in range(0, len(seq), size)]

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        keys = [self._key(t) for t in texts]
        found: dict[str, list[float]] = {}
        for chunk in self._chunks(keys):
            placeholders = ",".join("?" for _ in chunk)
            rows = self._conn.execute(
                f"SELECT key, vector FROM embeddings WHERE key IN ({placeholders})", chunk
            ).fetchall()
            found.update({k: json.loads(v) for k, v in rows})
        missing = [(k, t) for k, t in zip(keys, texts) if k not in found]
        # 同じ文が入力に複数回あっても provider には1回だけ渡す
        unique: dict[str, str] = {}
        for k, t in missing:
            unique.setdefault(k, t)
        if unique:
            unique_items = list(unique.items())
            for item_chunk in self._chunks(unique_items, PROVIDER_CHUNK_SIZE):
                chunk_keys = [k for k, _ in item_chunk]
                chunk_texts = [t for _, t in item_chunk]
                vectors = self._provider.embed(chunk_texts)
                if len(vectors) != len(chunk_texts):
                    raise ValueError(f"埋め込みの件数が一致しません: 要求 {len(chunk_texts)} / 応答 {len(vectors)}")
                self.misses += len(chunk_texts)
                for k, vec in zip(chunk_keys, vectors):
                    found[k] = list(vec)
                    self._conn.execute(
                        "INSERT OR REPLACE INTO embeddings (key, vector) VALUES (?, ?)", (k, json.dumps(vec))
                    )
            self._conn.commit()
        return [found[k] for k in keys]

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "EmbedCache":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
