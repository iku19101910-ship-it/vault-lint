import json
from pathlib import Path

from vault_lint.compile.state import changed_sources, file_hash, load_state, save_state
from vault_lint.vault.repo import Vault


def _vault(tmp_path: Path) -> Vault:
    (tmp_path / "10_sources").mkdir()
    (tmp_path / "10_sources" / "a.md").write_text("A\n", encoding="utf-8")
    (tmp_path / "10_sources" / "b.md").write_text("B\n", encoding="utf-8")
    (tmp_path / "10_sources" / "README.md").write_text("readme\n", encoding="utf-8")
    return Vault(tmp_path)


def test_file_hash_is_stable_hex(tmp_path: Path):
    p = tmp_path / "x.md"
    p.write_text("abc", encoding="utf-8")
    assert file_hash(p) == file_hash(p)
    assert len(file_hash(p)) == 64


def test_load_state_missing_returns_empty(tmp_path: Path):
    assert load_state(tmp_path / "state.json") == {"sources": {}}


def test_save_and_load_roundtrip(tmp_path: Path):
    p = tmp_path / "reports" / "state.json"
    save_state(p, {"sources": {"10_sources/a.md": "h"}})
    assert json.loads(p.read_text(encoding="utf-8")) == {"sources": {"10_sources/a.md": "h"}}
    assert load_state(p) == {"sources": {"10_sources/a.md": "h"}}


def test_changed_sources_detects_new_and_modified_and_skips_readme(tmp_path: Path):
    v = _vault(tmp_path)
    all_changed = changed_sources(v, {"sources": {}})
    assert [rel for rel, _ in all_changed] == ["10_sources/a.md", "10_sources/b.md"]
    state = {"sources": {rel: h for rel, h in all_changed}}
    assert changed_sources(v, state) == []
    (tmp_path / "10_sources" / "b.md").write_text("B2\n", encoding="utf-8")
    v.refresh()
    assert [rel for rel, _ in changed_sources(v, state)] == ["10_sources/b.md"]
