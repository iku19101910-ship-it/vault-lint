# vault-lint

Obsidian Vault の健全性を点検し、出典に裏付けられていない文を検出するツール。

設計書: docs/superpowers/specs/2026-09-14-vault-lint-design.md

## 開発

    python -m venv .venv
    .venv/Scripts/python -m pip install -e ".[dev]"
    .venv/Scripts/python -m pytest
