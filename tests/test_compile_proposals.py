import json
from datetime import datetime
from pathlib import Path

import pytest

from vault_lint.compile.proposals import (
    list_proposals, load_proposal, load_rendered, new_proposal_id, set_status, write_proposal,
)
from vault_lint.compile.types import CitedSentence, PageDraft, Proposal


def _proposal(pid="20260914-120000_機械学習"):
    pages = (
        PageDraft("summary", "要約", (), "一行", (CitedSentence("文。", (1,)),), "20_summaries/機械学習.md", False),
        PageDraft("concept", "教師あり学習", (), "一行", (CitedSentence("文。", (2,)),), "40_concepts/教師あり学習.md", True),
    )
    return Proposal(pid, "10_sources/機械学習.md", "abc", "2026-09-14", pages, {"40_concepts/教師あり学習.md": "h1"})


def test_new_proposal_id():
    assert new_proposal_id("10_sources/機械学習.md", datetime(2026, 9, 14, 12, 0, 0)) == "20260914-120000_機械学習"


def test_write_and_load_roundtrip(tmp_path: Path):
    p = _proposal()
    rendered = {"20_summaries/機械学習.md": "---\n---\n# 要約\n", "40_concepts/教師あり学習.md": "\n## 追記\n"}
    d = write_proposal(tmp_path, p, rendered)
    assert d == tmp_path / p.id
    assert (d / "new" / "20_summaries" / "機械学習.md").read_text(encoding="utf-8") == rendered["20_summaries/機械学習.md"]
    assert (d / "append" / "40_concepts" / "教師あり学習.md").read_text(encoding="utf-8") == rendered["40_concepts/教師あり学習.md"]
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "pending" and manifest["source_rel"] == "10_sources/機械学習.md"
    loaded = load_proposal(tmp_path, p.id)
    assert loaded == p
    assert load_rendered(tmp_path, loaded) == rendered


def test_write_proposal_rejects_duplicate_target_rel(tmp_path: Path):
    pages = (
        PageDraft("summary", "要約", (), "一行", (CitedSentence("文。", (1,)),), "20_summaries/機械学習.md", False),
        PageDraft("summary", "要約2", (), "一行", (CitedSentence("文。", (1,)),), "20_summaries/機械学習.md", False),
    )
    p = Proposal("id1", "10_sources/機械学習.md", "abc", "2026-09-14", pages, {})
    with pytest.raises(ValueError, match="同じファイル"):
        write_proposal(tmp_path, p, {"20_summaries/機械学習.md": "x"})
    assert not (tmp_path / "id1").exists()


def test_list_and_set_status(tmp_path: Path):
    write_proposal(tmp_path, _proposal("20260914-120000_a"), {"20_summaries/機械学習.md": "x", "40_concepts/教師あり学習.md": "y"})
    write_proposal(tmp_path, _proposal("20260914-110000_b"), {"20_summaries/機械学習.md": "x", "40_concepts/教師あり学習.md": "y"})
    assert [p.id for p in list_proposals(tmp_path)] == ["20260914-110000_b", "20260914-120000_a"]
    set_status(tmp_path, "20260914-110000_b", "approved")
    assert [p.id for p in list_proposals(tmp_path)] == ["20260914-120000_a"]
    assert [p.id for p in list_proposals(tmp_path, status=None)] == ["20260914-110000_b", "20260914-120000_a"]
    assert load_proposal(tmp_path, "20260914-110000_b").status == "approved"


def test_load_missing_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_proposal(tmp_path, "nope")
