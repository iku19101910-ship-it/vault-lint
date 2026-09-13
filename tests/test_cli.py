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
