from pathlib import Path

from vault_lint.lint.structure import check_structure
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _by_kind(findings, kind):
    return [f for f in findings if f.kind == kind]


def test_orphans():
    f = check_structure(Vault(FIXTURE))
    assert sorted(x.note_rel for x in _by_kind(f, "orphan")) == [
        "40_concepts/Supervised Learning.md",
        "40_concepts/教師なし学習.md",
    ]


def test_broken_links_excludes_citations():
    f = _by_kind(check_structure(Vault(FIXTURE)), "broken_link")
    assert len(f) == 1
    assert f[0].note_rel == "20_summaries/機械学習の概要.md"
    assert f[0].line_no == 10
    assert "存在しない概念" in f[0].detail


def test_duplicate_by_alias():
    f = _by_kind(check_structure(Vault(FIXTURE)), "duplicate")
    assert len(f) == 1
    pair = {f[0].note_rel, f[0].detail}
    assert pair == {"40_concepts/教師あり学習.md", "40_concepts/Supervised Learning.md"}
