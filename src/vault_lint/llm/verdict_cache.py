from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path


class VerdictCache:
    """sqlite に LLM 照合の verdict/reason をメモする。同じ (model_tag, 文, 段落群) を二度問い合わせない。"""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path)
        try:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS verdicts (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            self._conn.commit()
        except sqlite3.Error:
            self._conn.close()
            raise

    @staticmethod
    def _key(model_tag: str, sentence: str, paragraphs: list[str]) -> str:
        payload = model_tag + sentence + "\n" + "\n".join(paragraphs)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, model_tag: str, sentence: str, paragraphs: list[str]) -> dict | None:
        row = self._conn.execute(
            "SELECT value FROM verdicts WHERE key = ?", (self._key(model_tag, sentence, paragraphs),)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, model_tag: str, sentence: str, paragraphs: list[str], verdict: str, reason: str) -> None:
        key = self._key(model_tag, sentence, paragraphs)
        self._conn.execute(
            "INSERT OR REPLACE INTO verdicts (key, value) VALUES (?, ?)",
            (key, json.dumps({"verdict": verdict, "reason": reason}, ensure_ascii=False)),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "VerdictCache":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
