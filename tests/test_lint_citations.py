from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def test_classifies_summary_sentences():
    v = Vault(FIXTURE)
    note = v.read_note("20_summaries/機械学習の概要.md")
    findings = classify_citations(v, note)
    kinds = [(f.kind, f.line_no) for f in findings]
    assert kinds == [
        ("cited", 7),
        ("cited", 8),
        ("uncited", 8),
        ("broken_citation", 9),
        ("uncited", 10),
    ]
    broken = findings[3]
    assert "p9" in broken.detail
    assert broken.text == "強化学習は報酬で学ぶ。"
    assert findings[0].detail == "10_sources/機械学習.md#p1"


def test_missing_source_file_is_broken_citation(tmp_path: Path):
    (tmp_path / "20_summaries").mkdir()
    (tmp_path / "20_summaries" / "a.md").write_text("文。[[10_sources/ない#p1]]\n", encoding="utf-8")
    v = Vault(tmp_path)
    f = classify_citations(v, v.read_note("20_summaries/a.md"))
    assert f[0].kind == "broken_citation"
    assert "ない.md" in f[0].detail


def test_source_with_unterminated_fence_is_broken_citation(tmp_path: Path):
    (tmp_path / "10_sources").mkdir()
    (tmp_path / "20_summaries").mkdir()
    (tmp_path / "10_sources" / "s.md").write_text("p\n```\ncode\n", encoding="utf-8")
    (tmp_path / "20_summaries" / "a.md").write_text("文。[[10_sources/s#p1]]\n", encoding="utf-8")
    v = Vault(tmp_path)
    f = classify_citations(v, v.read_note("20_summaries/a.md"))
    assert f[0].kind == "broken_citation"
    assert "閉じていません" in f[0].detail
