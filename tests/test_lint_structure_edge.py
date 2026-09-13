from pathlib import Path

from vault_lint.lint.structure import check_structure
from vault_lint.vault.repo import Vault

VAULT_EDGE = Path(__file__).parent / "fixtures" / "vault_edge"


def _by_kind(findings, kind):
    return [f for f in findings if f.kind == kind]


def test_broken_link_inside_fenced_code_block_is_not_reported():
    findings = check_structure(Vault(VAULT_EDGE))
    broken = _by_kind(findings, "broken_link")
    assert broken == []


def test_ambiguous_link_target_is_reported_with_candidates():
    findings = check_structure(Vault(VAULT_EDGE))
    ambiguous = _by_kind(findings, "ambiguous_link")
    assert len(ambiguous) == 1
    f = ambiguous[0]
    assert f.note_rel == "20_summaries/note.md"
    assert "候補が複数あります" in f.detail
    assert "30_entities/x.md" in f.detail
    assert "40_concepts/x.md" in f.detail
