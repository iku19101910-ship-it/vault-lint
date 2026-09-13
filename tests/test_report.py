import json
from pathlib import Path

import pytest

from vault_lint.lint.report import build_result, render_markdown, write_reports
from vault_lint.models import Citation, LintFinding
from vault_lint.vault.repo import Vault


def _sample():
    citation = Citation(source_rel="10_sources/x.md", paragraph=1, raw="[[10_sources/x#p1]]")
    return [
        LintFinding("uncited", "20_summaries/a.md", 8, "深層学習は普及した。"),
        LintFinding("broken_citation", "20_summaries/a.md", 9, "強化学習。", "段落 p9 は存在しません"),
        LintFinding("cited", "20_summaries/a.md", 7, "機械学習は。", "10_sources/x.md#p1", citations=(citation,)),
        LintFinding("orphan", "40_concepts/b.md", 0, "b", "どのノートからもリンクされていません"),
    ]


def test_build_result_counts_by_kind():
    r = build_result(_sample(), "2026-09-14")
    assert r.counts == {"uncited": 1, "broken_citation": 1, "cited": 1, "orphan": 1}


def test_render_markdown_lists_problems_but_not_cited():
    md = render_markdown(build_result(_sample(), "2026-09-14"))
    assert "# Lint Report 2026-09-14" in md
    assert "uncited: 1" in md
    assert "深層学習は普及した。" in md
    assert "機械学習は。" not in md
    assert "20_summaries/a.md:9" in md


def test_write_reports_creates_both_files(tmp_path: Path):
    vault_root = tmp_path / "vault"
    vault_root.mkdir(parents=True)
    vault = Vault(vault_root)
    md_path, json_path = write_reports(build_result(_sample(), "2026-09-14"), vault, tmp_path / "reports")
    assert md_path == vault_root / "90_system" / "lint_report.md"
    assert json_path == tmp_path / "reports" / "lint_2026-09-14.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["schema"] == 1
    assert data["vault"] == str(vault_root)
    assert data["date"] == "2026-09-14"
    assert data["counts"]["cited"] == 1
    assert len(data["findings"]) == 4
    cited = next(f for f in data["findings"] if f["kind"] == "cited")
    assert cited["citations"] == [
        {"source_rel": "10_sources/x.md", "paragraph": 1, "raw": "[[10_sources/x#p1]]"}
    ]


def test_write_reports_refuses_missing_vault(tmp_path: Path):
    missing = tmp_path / "no_such_vault"
    with pytest.raises(FileNotFoundError, match="vault"):
        Vault(missing)
    assert not missing.exists()


def test_markdown_lists_unsupported_but_not_supported():
    fs = [
        LintFinding("supported", "20_summaries/a.md", 7, "良い文。", "embedding max=0.9"),
        LintFinding("unsupported", "20_summaries/a.md", 8, "悪い文。", "llm: no — 段落にない"),
        LintFinding("verify_error", "20_summaries/a.md", 9, "困る文。", "照合できませんでした: x"),
    ]
    md = render_markdown(build_result(fs, "2026-09-14"))
    assert "悪い文。" in md and "困る文。" in md and "良い文。" not in md
    assert "unsupported: 1" in md and "supported: 1" in md
