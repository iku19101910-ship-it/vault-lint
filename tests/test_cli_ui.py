import sys
from pathlib import Path

from vault_lint import cli


def test_ui_launches_streamlit_with_env(tmp_path: Path, monkeypatch):
    seen = {}

    def fake_run(args, env=None, **kw):
        seen["args"] = args
        seen["env"] = env
        class R: returncode = 0
        return R()

    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    monkeypatch.setattr(cli, "_streamlit_available", lambda: True)
    code = cli.main(["ui", "--vault", str(tmp_path), "--port", "8600"])
    assert code == 0
    assert seen["args"][:3] == [sys.executable, "-m", "streamlit"] and "run" in seen["args"]
    assert seen["args"][-2:] == ["--server.port", "8600"]
    assert seen["env"]["VAULT_LINT_VAULT"] == str(tmp_path)
    assert seen["args"][4].endswith("app.py")


def test_ui_without_streamlit_exits_2(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_streamlit_available", lambda: False)
    assert cli.main(["ui", "--vault", str(tmp_path)]) == 2
    assert "streamlit" in capsys.readouterr().err
