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
