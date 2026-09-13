import shutil
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")

APP = Path(__file__).parents[1] / "src" / "vault_lint" / "ui" / "app.py"
REPORTS = Path(__file__).parent / "fixtures" / "reports"
VAULT = Path(__file__).parent / "fixtures" / "vault"


def _run(tmp_path: Path, monkeypatch):
    vault = tmp_path / "vault"
    shutil.copytree(VAULT, vault)
    reports = tmp_path / "reports"
    shutil.copytree(REPORTS, reports)
    monkeypatch.setenv("VAULT_LINT_VAULT", str(vault))
    monkeypatch.setenv("VAULT_LINT_REPORTS", str(reports))
    monkeypatch.setenv("VAULT_LINT_PROPOSALS", str(tmp_path / "proposals"))
    at = st_testing.AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    return at


def test_app_renders_without_exception(tmp_path: Path, monkeypatch):
    at = _run(tmp_path, monkeypatch)
    assert not at.exception
    texts = " ".join(t.value for t in at.markdown) + " ".join(c.value for c in at.caption)
    assert "2026-09-14" in texts or any("2026-09-14" in str(x) for x in at.get("expander"))


def test_app_shows_proposals_list(tmp_path: Path, monkeypatch):
    from vault_lint.compile.proposals import write_proposal
    from vault_lint.compile.types import CitedSentence, PageDraft, Proposal
    p = Proposal("20260914-120000_s", "10_sources/機械学習.md", "h", "2026-09-14",
                 (PageDraft("summary", "S", (), "line", (CitedSentence("文。", (1,)),), "20_summaries/s.md", False),))
    write_proposal(tmp_path / "proposals", p, {"20_summaries/s.md": "# S\n"})
    at = _run(tmp_path, monkeypatch)
    assert not at.exception
    assert any("20260914-120000_s" in e.label for e in at.expander)
