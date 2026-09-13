from pathlib import Path

import pytest

from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def test_iter_notes_default_folders_and_sorted():
    v = Vault(FIXTURE)
    rels = [n.rel for n in v.iter_notes()]
    assert rels == [
        "20_summaries/機械学習の概要.md",
        "40_concepts/Supervised Learning.md",
        "40_concepts/教師あり学習.md",
        "40_concepts/教師なし学習.md",
    ]


def test_iter_notes_all_includes_sources_and_system():
    v = Vault(FIXTURE)
    rels = [n.rel for n in v.iter_notes(folders=None)]
    assert "10_sources/機械学習.md" in rels
    assert "90_system/index.md" in rels


def test_read_note_has_frontmatter_body_and_offset():
    n = Vault(FIXTURE).read_note("20_summaries/機械学習の概要.md")
    assert n.frontmatter["type"] == "summary"
    assert n.body.startswith("# 機械学習の概要")
    assert n.body_offset == 5


def test_resolve_link_by_rel_and_by_basename():
    v = Vault(FIXTURE)
    assert v.resolve_link("40_concepts/教師あり学習") == "40_concepts/教師あり学習.md"
    assert v.resolve_link("教師あり学習") == "40_concepts/教師あり学習.md"
    assert v.resolve_link("40_concepts/存在しない概念") is None


VAULT_EDGE = Path(__file__).parent / "fixtures" / "vault_edge"


def test_resolve_link_detail_ok_missing_ambiguous():
    v = Vault(VAULT_EDGE)
    assert v.resolve_link_detail("40_concepts/x") == ("ok", ["40_concepts/x.md"])
    status, matches = v.resolve_link_detail("x")
    assert status == "ambiguous"
    assert sorted(matches) == ["30_entities/x.md", "40_concepts/x.md"]
    assert v.resolve_link_detail("存在しない") == ("missing", [])
    assert v.resolve_link("x") is None


def test_source_paragraphs_and_missing_source():
    v = Vault(FIXTURE)
    assert len(v.source_paragraphs("10_sources/機械学習.md")) == 3
    with pytest.raises(FileNotFoundError):
        v.source_paragraphs("10_sources/ない.md")


def test_write_note_refuses_sources(tmp_path: Path):
    v = Vault(tmp_path)
    with pytest.raises(PermissionError):
        v.write_note("10_sources/x.md", "text")
    v.write_note("20_summaries/x.md", "text")
    assert (tmp_path / "20_summaries" / "x.md").read_text(encoding="utf-8") == "text"


@pytest.mark.parametrize(
    "rel",
    ["10_sources/x.md", "./10_sources/x.md", "20_summaries/../10_sources/x.md"],
)
def test_write_note_refuses_sources_variants(tmp_path: Path, rel: str):
    v = Vault(tmp_path)
    with pytest.raises(PermissionError):
        v.write_note(rel, "text")
    assert not (tmp_path / "10_sources" / "x.md").exists()


def test_write_note_refuses_outside_vault(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    v = Vault(vault)
    with pytest.raises(PermissionError):
        v.write_note(str(tmp_path / "outside.md"), "text")
    with pytest.raises(PermissionError):
        v.write_note("../outside.md", "text")
    assert not (tmp_path / "outside.md").exists()
