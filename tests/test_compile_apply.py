import json
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from vault_lint.compile.apply import append_log, approve, reject, update_index
from vault_lint.compile.proposals import load_proposal
from vault_lint.compile.runner import run_compile
from vault_lint.compile.state import load_state
from vault_lint.llm.provider import FakeProvider
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"
NOW = datetime(2026, 9, 14, 12, 0, 0)
INDEX = "# Index\n\n## Sources\n\nまだありません。\n\n## Concepts\n\n- [[40_concepts/既存]] — 既存\n"


def _good():
    return {
        "summary": {"title": "機械学習の要約", "aliases": [], "summary_line": "概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [{"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き",
                   "existing_rel": "40_concepts/教師あり学習.md",
                   "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]}],
    }


def _setup(tmp_path: Path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE, vault)
    (vault / "90_system" / "index.md").write_text(INDEX, encoding="utf-8")
    (vault / "90_system" / "log.md").write_text("# Log\n", encoding="utf-8")
    rep = run_compile(vault, FakeProvider(responses=[_good()]), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    return vault, rep.created[0]


def test_update_index_replaces_placeholder_and_appends_and_is_idempotent():
    t = update_index(INDEX, "summary", "20_summaries/機械学習.md", "概要")
    assert "## Sources\n\n- [[20_summaries/機械学習]] — 概要\n" in t and "まだありません" not in t.split("## Concepts")[0]
    t = update_index(t, "concept", "40_concepts/新規.md", "新")
    assert "- [[40_concepts/既存]] — 既存\n- [[40_concepts/新規]] — 新\n" in t
    assert update_index(t, "concept", "40_concepts/新規.md", "新") == t
    t = update_index(t, "entity", "30_entities/人.md", "人")
    assert t.rstrip().endswith("## Entities\n\n- [[30_entities/人]] — 人")


def test_update_index_recognizes_aliased_link_as_duplicate():
    text = "# Index\n\n## Concepts\n\n- [[40_concepts/新規|表示名]] — 説明\n"
    t = update_index(text, "concept", "40_concepts/新規.md", "説明")
    assert t == text  # 別名付きリンクが既にあるので追加しない


def test_update_index_omits_dash_suffix_when_summary_line_empty():
    t = update_index(INDEX, "concept", "40_concepts/新規.md", "")
    assert "- [[40_concepts/新規]]\n" in t
    assert "- [[40_concepts/新規]] —" not in t


def test_append_log():
    t = append_log("# Log\n", "2026-09-14", "id1", ["a.md", "b.md"])
    assert t.endswith("\n## 2026-09-14 | compile approve id1\n\n- a.md\n- b.md\n")


def test_approve_writes_pages_index_log_state_decisions(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    written = approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert written == ["20_summaries/機械学習.md", "40_concepts/教師あり学習.md"]
    v = Vault(vault)
    summary = v.read_note("20_summaries/機械学習.md")
    assert summary.frontmatter["type"] == "summary"
    concept = (vault / "40_concepts" / "教師あり学習.md").read_text(encoding="utf-8")
    assert concept.startswith("---\ntype: concept") and "## 機械学習 より（2026-09-14）" in concept
    index = (vault / "90_system" / "index.md").read_text(encoding="utf-8")
    assert "- [[20_summaries/機械学習]] — 概要" in index
    assert "- [[40_concepts/教師あり学習]] — ラベル付き" in index
    log = (vault / "90_system" / "log.md").read_text(encoding="utf-8")
    assert f"compile approve {pid}" in log
    assert "10_sources/機械学習.md" in load_state(tmp_path / "state.json")["sources"]
    dec = [json.loads(l) for l in (tmp_path / "decisions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert dec[0]["proposal_id"] == pid and dec[0]["decision"] == "approved"
    assert load_proposal(tmp_path / "proposals", pid).status == "approved"


def test_approve_append_merges_frontmatter_aliases_sources_updated(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    v = Vault(vault)
    concept = v.read_note("40_concepts/教師あり学習.md")
    # 既存の別名は維持され、出典が追加され、updatedが設定される。本文は末尾に追記されただけ
    assert concept.frontmatter["aliases"] == ["Supervised Learning"]
    assert concept.frontmatter["sources"] == ["[[10_sources/機械学習]]"]
    assert concept.frontmatter["updated"] == "2026-09-14"
    assert concept.frontmatter["type"] == "concept"
    assert concept.body.startswith("# 教師あり学習\n")
    assert "正解ラベル付きデータで学習する方式。[[10_sources/機械学習#p2]]" in concept.body
    assert "正解ラベルを使う。[[10_sources/機械学習#p2]]" in concept.body


def test_approve_append_gives_minimal_frontmatter_when_target_has_none(tmp_path: Path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE, vault)
    (vault / "90_system" / "index.md").write_text(INDEX, encoding="utf-8")
    (vault / "90_system" / "log.md").write_text("# Log\n", encoding="utf-8")
    (vault / "40_concepts" / "教師あり学習.md").write_text("# 教師あり学習\n\n既存の本文。\n", encoding="utf-8")
    rep = run_compile(vault, FakeProvider(responses=[_good()]), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    approve(vault, tmp_path / "proposals", rep.created[0], tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    v = Vault(vault)
    concept = v.read_note("40_concepts/教師あり学習.md")
    assert concept.frontmatter["type"] == "concept"
    assert concept.frontmatter["status"] == "draft"
    assert concept.frontmatter["created"] == "2026-09-14"
    assert concept.frontmatter["updated"] == "2026-09-14"
    assert concept.frontmatter["sources"] == ["[[10_sources/機械学習]]"]
    assert concept.body.startswith("# 教師あり学習\n\n既存の本文。\n")
    assert load_proposal(tmp_path / "proposals", rep.created[0]).status == "approved"


def test_approve_aborts_when_target_changed_and_writes_nothing(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    (vault / "40_concepts" / "教師あり学習.md").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="変わりました"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert not (vault / "20_summaries" / "機械学習.md").exists()
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_aborts_when_source_changed_and_writes_nothing(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    (vault / "10_sources" / "機械学習.md").write_text("書き換えた資料\n", encoding="utf-8")
    with pytest.raises(ValueError, match="資料が変わりました"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert not (vault / "20_summaries" / "機械学習.md").exists()
    assert not (vault / "40_concepts" / "教師あり学習.md").read_text(encoding="utf-8").endswith("正解ラベルを使う。\n")
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_aborts_when_source_missing_and_writes_nothing(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    (vault / "10_sources" / "機械学習.md").unlink()
    with pytest.raises(ValueError, match="資料が変わりました"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert not (vault / "20_summaries" / "機械学習.md").exists()
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_rolls_back_already_written_pages_when_a_later_write_fails(tmp_path: Path, monkeypatch):
    vault, pid = _setup(tmp_path)
    original_calls = Vault.write_note
    calls = {"n": 0}

    def flaky_write_note(self, rel, text):
        calls["n"] += 1
        if calls["n"] == 2:
            raise PermissionError("書き込み失敗（模擬）")
        return original_calls(self, rel, text)

    monkeypatch.setattr(Vault, "write_note", flaky_write_note)
    with pytest.raises(PermissionError):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert not (vault / "20_summaries" / "機械学習.md").exists()
    concept_text = (vault / "40_concepts" / "教師あり学習.md").read_text(encoding="utf-8")
    assert "正解ラベルを使う。" not in concept_text
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_rolls_back_pages_when_index_write_fails(tmp_path: Path, monkeypatch):
    vault, pid = _setup(tmp_path)
    original = Vault.write_note

    def flaky(self, rel, text):
        if rel == "90_system/index.md":
            raise PermissionError("index書き込み失敗（模擬）")
        return original(self, rel, text)

    monkeypatch.setattr(Vault, "write_note", flaky)
    with pytest.raises(PermissionError):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert not (vault / "20_summaries" / "機械学習.md").exists()
    concept_text = (vault / "40_concepts" / "教師あり学習.md").read_text(encoding="utf-8")
    assert "正解ラベルを使う。" not in concept_text
    index_text = (vault / "90_system" / "index.md").read_text(encoding="utf-8")
    assert index_text == INDEX
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_raises_with_note_when_restore_itself_fails(tmp_path: Path, monkeypatch):
    vault, pid = _setup(tmp_path)
    original = Vault.write_note
    calls = {"n": 0}

    def flaky(self, rel, text):
        calls["n"] += 1
        n = calls["n"]
        # 呼び出し順: 1=要約(新規), 2=概念(追記), 3=index（ここで失敗）,
        # 4=ロールバックによる概念ページの復元書き込み（ここも失敗させる）
        if n == 3:
            raise PermissionError("index書き込み失敗（模擬）")
        if n == 4:
            raise OSError("復元失敗（模擬）")
        return original(self, rel, text)

    monkeypatch.setattr(Vault, "write_note", flaky)
    with pytest.raises(PermissionError, match="教師あり学習"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_reports_completed_steps_when_state_save_fails(tmp_path: Path, monkeypatch):
    vault, pid = _setup(tmp_path)
    from vault_lint.compile import apply as apply_mod

    def boom(path, state):
        raise OSError("state保存失敗（模擬）")

    monkeypatch.setattr(apply_mod, "save_state", boom)
    with pytest.raises(RuntimeError, match="完了: なし"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    # vault への書き込み自体は既に確定している（ロールバックされない）
    assert (vault / "20_summaries" / "機械学習.md").exists()
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_twice_is_rejected(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    with pytest.raises(ValueError, match="pending"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")


def test_reject_records_reason(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    reject(tmp_path / "proposals", pid, tmp_path / "decisions.jsonl", reason="要約が浅い", date="2026-09-14")
    assert load_proposal(tmp_path / "proposals", pid).status == "rejected"
    dec = json.loads((tmp_path / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert dec["decision"] == "rejected" and dec["reason"] == "要約が浅い"
    assert not (vault / "20_summaries" / "機械学習.md").exists()


def test_decision_row_has_timestamp_and_structured_pages(tmp_path: Path):
    import re

    vault, pid = _setup(tmp_path)
    approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    dec = json.loads((tmp_path / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert dec["proposal_id"] == pid
    assert dec["source_rel"] == "10_sources/機械学習.md"
    assert dec["decision"] == "approved"
    assert dec["reason"] == ""
    assert dec["date"] == "2026-09-14"
    assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$", dec["timestamp"])
    assert dec["pages"] == [
        {"rel": "20_summaries/機械学習.md", "kind": "summary", "is_append": False, "sentences": 1},
        {"rel": "40_concepts/教師あり学習.md", "kind": "concept", "is_append": True, "sentences": 1},
    ]
