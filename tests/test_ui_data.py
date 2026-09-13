from pathlib import Path

from vault_lint.ui.data import (
    filter_findings, latest, load_eval_reports, load_lint_reports, paragraph_text, proposal_diff, proposal_view,
    trend_table,
)
from vault_lint.vault.repo import Vault

REPORTS = Path(__file__).parent / "fixtures" / "reports"
VAULT = Path(__file__).parent / "fixtures" / "vault"


def test_load_lint_reports_sorted_and_skips_broken(tmp_path: Path):
    import shutil
    shutil.copytree(REPORTS, tmp_path / "r")
    (tmp_path / "r" / "lint_2026-09-15.json").write_text("{broken", encoding="utf-8")
    res = load_lint_reports(tmp_path / "r")
    assert [r["date"] for r in res.reports] == ["2026-09-13", "2026-09-14"]
    assert len(res.errors) == 1 and "lint_2026-09-15.json" in res.errors[0]


def test_trend_table_fills_missing_kinds():
    rows = trend_table(load_lint_reports(REPORTS).reports, ("uncited", "unsupported"))
    assert rows == [{"date": "2026-09-13", "uncited": 3, "unsupported": 0},
                    {"date": "2026-09-14", "uncited": 1, "unsupported": 2}]


def test_latest_and_filter():
    reports = load_lint_reports(REPORTS).reports
    rep = latest(reports)
    assert rep["date"] == "2026-09-14"
    assert [f["kind"] for f in filter_findings(rep, {"unsupported"}, "")] == ["unsupported"]
    assert filter_findings(rep, None, "a.md")[0]["note_rel"] == "20_summaries/a.md"
    assert latest([]) is None


def test_paragraph_text_ok_and_missing():
    v = Vault(VAULT)
    assert paragraph_text(v, "10_sources/機械学習.md", 2).startswith("教師あり学習では")
    assert "読めません" in paragraph_text(v, "10_sources/ない.md", 1)
    assert "読めません" in paragraph_text(v, "10_sources/機械学習.md", 9)


def test_paragraph_text_rejects_zero_and_negative():
    v = Vault(VAULT)
    assert "読めません" in paragraph_text(v, "10_sources/機械学習.md", 0)
    assert "読めません" in paragraph_text(v, "10_sources/機械学習.md", -1)


def test_load_eval_reports():
    res = load_eval_reports(REPORTS)
    assert len(res.reports) == 1 and res.reports[0]["results"][0]["method"] == "embedding"


def test_proposal_view(tmp_path: Path):
    from vault_lint.compile.proposals import write_proposal
    from vault_lint.compile.types import CitedSentence, PageDraft, Proposal
    p = Proposal("20260914-120000_s", "10_sources/s.md", "h", "2026-09-14",
                 (PageDraft("summary", "S", (), "line", (CitedSentence("文。", (1,)),), "20_summaries/s.md", False),))
    write_proposal(tmp_path, p, {"20_summaries/s.md": "# S\n"})
    view = proposal_view(tmp_path, p)
    assert view == [{"target_rel": "20_summaries/s.md", "kind": "summary", "is_append": False, "content": "# S\n"}]


def test_proposal_diff_new_page_shows_all_lines_added(tmp_path: Path):
    from vault_lint.compile.proposals import write_proposal
    from vault_lint.compile.types import CitedSentence, PageDraft, Proposal
    p = Proposal("20260914-120000_s", "10_sources/s.md", "h", "2026-09-14",
                 (PageDraft("summary", "S", (), "line", (CitedSentence("文。", (1,)),), "20_summaries/s.md", False),))
    proposals_dir = tmp_path / "proposals"
    write_proposal(proposals_dir, p, {"20_summaries/s.md": "# S\n文。\n"})
    rows = proposal_diff(tmp_path / "vault", proposals_dir, p)
    assert len(rows) == 1
    row = rows[0]
    assert row["target_rel"] == "20_summaries/s.md" and row["is_append"] is False
    assert row["content"] == "# S\n文。\n"
    assert "+# S" in row["diff"] and "+文。" in row["diff"]
    removed_lines = [line for line in row["diff"].splitlines() if line.startswith("-") and not line.startswith("---")]
    assert removed_lines == []  # 削除行は無い（新規ページなので全行追加）


def test_proposal_diff_append_merges_frontmatter_and_appends(tmp_path: Path):
    import shutil
    from vault_lint.compile.proposals import write_proposal
    from vault_lint.compile.types import CitedSentence, PageDraft, Proposal
    vault_dir = tmp_path / "vault"
    shutil.copytree(VAULT, vault_dir)
    target_rel = "40_concepts/教師あり学習.md"
    before = (vault_dir / target_rel).read_text(encoding="utf-8-sig")
    p = Proposal("20260914-120000_x", "10_sources/機械学習.md", "h", "2026-09-14",
                 (PageDraft("concept", "教師あり学習", ("Supervised",), "line",
                            (CitedSentence("追記文。", (2,)),), target_rel, True),))
    proposals_dir = tmp_path / "proposals"
    write_proposal(proposals_dir, p, {target_rel: "追記文。[[10_sources/機械学習#p2]]\n"})
    rows = proposal_diff(vault_dir, proposals_dir, p)
    assert len(rows) == 1
    row = rows[0]
    assert row["is_append"] is True
    assert "追記文。" in row["content"] and "追記文。" in row["diff"]
    assert "Supervised" in row["content"]  # 別名がマージされている
    assert "# 教師あり学習" in row["content"]  # 既存の本文は保持されている
    assert before != row["content"]
