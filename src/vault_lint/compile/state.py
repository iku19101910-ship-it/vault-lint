from __future__ import annotations

import hashlib
import json
from pathlib import Path

from vault_lint.vault.repo import Vault

SOURCES_DIR = "10_sources"
_SKIP_NAMES = {"README.md"}


def file_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_state(path: Path) -> dict:
    path = Path(path)
    if not path.is_file():
        return {"sources": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
        raise ValueError(f"state ファイルの形式が不正です: {path}")
    return data


def save_state(path: Path, state: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def changed_sources(vault: Vault, state: dict) -> list[tuple[str, str]]:
    known = state.get("sources", {})
    out: list[tuple[str, str]] = []
    for rel in vault.iter_rels(folders=(SOURCES_DIR,)):
        if Path(rel).name in _SKIP_NAMES:
            continue
        h = file_hash(vault.root / rel)
        if known.get(rel) != h:
            out.append((rel, h))
    return out
