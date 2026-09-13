import json
from pathlib import Path

import pytest

from vault_lint.lint.report import build_result, render_markdown, write_reports
from vault_lint.models import LintFinding


def _sample():
    return [
        LintFinding("uncited", "20_summaries/a.md", 8, "深層学習は普及した。"),
        LintFinding("broken_citation", "20_summaries/a.md", 9, "強化学習。", "段落 p9 は存在しません"),
        LintFinding("cited", "20_summaries/a.md", 7, "機械学習は。", "10_sources/x.md#p1"),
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
    vault = tmp_path / "vault"
    (vault / "90_system").mkdir(parents=True)
    md_path, json_path = write_reports(build_result(_sample(), "2026-09-14"), vault, tmp_path / "reports")
    assert md_path == vault / "90_system" / "lint_report.md"
    assert json_path == tmp_path / "reports" / "lint_2026-09-14.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["date"] == "2026-09-14"
    assert data["counts"]["cited"] == 1
    assert len(data["findings"]) == 4


def test_write_reports_refuses_missing_vault(tmp_path: Path):
    missing = tmp_path / "no_such_vault"
    with pytest.raises(FileNotFoundError, match="vault"):
        write_reports(build_result(_sample(), "2026-09-14"), missing, tmp_path / "reports")
    assert not missing.exists()
