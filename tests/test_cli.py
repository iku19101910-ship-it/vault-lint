import json
import shutil
from pathlib import Path

from vault_lint.cli import main
from vault_lint.lint.runner import run_lint

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _copy_vault(tmp_path: Path) -> Path:
    dst = tmp_path / "vault"
    shutil.copytree(FIXTURE, dst)
    return dst


def test_run_lint_on_fixture(tmp_path: Path):
    vault = _copy_vault(tmp_path)
    r = run_lint(vault, tmp_path / "reports", date="2026-09-14")
    assert r.counts["uncited"] == 2
    assert r.counts["broken_citation"] == 1
    assert r.counts["cited"] == 5
    assert r.counts["orphan"] == 2
    assert r.counts["broken_link"] == 1
    assert r.counts["duplicate"] == 1
    assert (vault / "90_system" / "lint_report.md").exists()
    assert (tmp_path / "reports" / "lint_2026-09-14.json").exists()


def test_cli_exit_code_and_output(tmp_path: Path, capsys):
    vault = _copy_vault(tmp_path)
    code = main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--date", "2026-09-14"])
    out = capsys.readouterr().out
    assert code == 1
    assert "uncited: 2" in out
    data = json.loads((tmp_path / "reports" / "lint_2026-09-14.json").read_text(encoding="utf-8"))
    assert data["counts"]["uncited"] == 2


def test_cli_missing_vault_fails_clearly(tmp_path: Path, capsys):
    code = main(["lint", "--vault", str(tmp_path / "nope")])
    assert code == 2
    assert "vault が見つかりません" in capsys.readouterr().err


def test_unreadable_note_becomes_parse_error_and_others_still_lint(tmp_path: Path):
    vault = _copy_vault(tmp_path)
    (vault / "20_summaries" / "broken.md").write_text(
        "---\ntype: summary\n# 閉じていない frontmatter\n", encoding="utf-8"
    )
    r = run_lint(vault, tmp_path / "reports", date="2026-09-14")
    assert r.counts["parse_error"] == 1
    parse_errors = [f for f in r.findings if f.kind == "parse_error"]
    assert parse_errors[0].note_rel == "20_summaries/broken.md"
    # 壊れていない他のノートの結果はそのまま出る
    assert r.counts["uncited"] == 2
    assert r.counts["cited"] == 5


def test_cli_invalid_date_exits_2(tmp_path: Path, capsys):
    import pytest

    vault = _copy_vault(tmp_path)
    with pytest.raises(SystemExit) as exc_info:
        main(["lint", "--vault", str(vault), "--date", "not-a-date"])
    assert exc_info.value.code == 2
    assert "date" in capsys.readouterr().err


def test_cli_exit_code_1_when_only_parse_error(tmp_path: Path):
    vault = _copy_vault(tmp_path)
    (vault / "20_summaries" / "broken.md").write_text(
        "---\ntype: summary\n# 閉じていない frontmatter\n", encoding="utf-8"
    )
    code = main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--date", "2026-09-14"])
    assert code == 1


def test_lint_verify_llm_with_fake_provider(tmp_path: Path, capsys, monkeypatch):
    from vault_lint import cli
    from vault_lint.llm.provider import FakeProvider
    vault = _copy_vault(tmp_path)
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(
        responses=[{"verdict": "yes", "reason": ""}] * 10))
    code = main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--date", "2026-09-14",
                 "--verify", "llm", "--provider", "fake"])
    out = capsys.readouterr().out
    assert "supported: 5" in out and "cited: 0" in out and "照合: method=llm" in out
    data = json.loads((tmp_path / "reports" / "lint_2026-09-14.json").read_text(encoding="utf-8"))
    assert data["verify"]["method"] == "llm" and data["verify"]["checked"] == 5
    assert code == 1  # uncited が残っている


def test_lint_verify_embedding_uses_cache_file(tmp_path: Path, monkeypatch):
    from vault_lint import cli
    from vault_lint.llm.provider import FakeProvider
    vault = _copy_vault(tmp_path)
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(dim=4))
    main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--verify", "embedding",
          "--provider", "fake", "--threshold", "0.5"])
    assert (tmp_path / "reports" / "embed_cache.sqlite").exists()


def test_lint_verify_requires_provider_config(tmp_path: Path, capsys, monkeypatch):
    from vault_lint import cli as cli_module

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(cli_module, "_load_env", lambda env_file: None)  # 実物の .env を読み込ませない
    vault = _copy_vault(tmp_path)
    code = main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--verify", "llm"])
    assert code == 2 and "GEMINI_API_KEY" in capsys.readouterr().err
