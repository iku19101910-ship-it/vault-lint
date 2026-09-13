import json
import shutil
from pathlib import Path

import pytest

from vault_lint import cli
from vault_lint.llm.provider import FakeProvider

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _good():
    return {
        "summary": {"title": "機械学習の要約", "aliases": [], "summary_line": "概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [{"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き",
                   "existing_rel": "40_concepts/教師あり学習.md",
                   "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]}],
    }


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    dst = tmp_path / "vault"
    shutil.copytree(FIXTURE, dst)
    (dst / "90_system" / "log.md").write_text("# Log\n", encoding="utf-8")
    return dst


def _args(tmp_path: Path, *rest: str) -> list[str]:
    return [*rest, "--proposals", str(tmp_path / "proposals")]


def test_compile_proposals_approve_flow(vault: Path, tmp_path: Path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[_good()]))
    code = cli.main(_args(tmp_path, "compile", "--vault", str(vault), "--provider", "fake",
                          "--state", str(tmp_path / "state.json")))
    out = capsys.readouterr().out
    assert code == 0
    assert "作成: 1" in out and "_機械学習" in out

    code = cli.main(_args(tmp_path, "proposals"))
    out = capsys.readouterr().out
    assert code == 0 and "pending" in out and "10_sources/機械学習.md" in out
    pid = [l for l in out.splitlines() if "pending" in l][0].split()[0]

    code = cli.main(_args(tmp_path, "approve", pid, "--vault", str(vault),
                          "--state", str(tmp_path / "state.json"), "--decisions", str(tmp_path / "decisions.jsonl")))
    out = capsys.readouterr().out
    assert code == 0 and "20_summaries/機械学習.md" in out
    assert (vault / "20_summaries" / "機械学習.md").exists()
    assert json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))["sources"]

    code = cli.main(_args(tmp_path, "proposals"))
    assert "pending" not in capsys.readouterr().out


def test_compile_exit_1_when_source_skipped(vault: Path, tmp_path: Path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[]))
    code = cli.main(_args(tmp_path, "compile", "--vault", str(vault), "--provider", "fake",
                          "--state", str(tmp_path / "state.json")))
    out = capsys.readouterr().out
    assert code == 1 and "飛ばした: 1" in out


def test_reject_flow(vault: Path, tmp_path: Path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[_good()]))
    cli.main(_args(tmp_path, "compile", "--vault", str(vault), "--provider", "fake", "--state", str(tmp_path / "state.json")))
    pid = [l for l in capsys.readouterr().out.splitlines() if "_機械学習" in l][0].split()[-1]
    code = cli.main(_args(tmp_path, "reject", pid, "--decisions", str(tmp_path / "decisions.jsonl"), "--reason", "浅い"))
    assert code == 0
    row = json.loads((tmp_path / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["decision"] == "rejected" and row["reason"] == "浅い"


def test_approve_unknown_id_exits_2(vault: Path, tmp_path: Path, capsys):
    code = cli.main(_args(tmp_path, "approve", "nope", "--vault", str(vault)))
    assert code == 2 and "見つかりません" in capsys.readouterr().err


def test_unexpected_provider_error_does_not_escape_as_traceback(vault: Path, tmp_path: Path, capsys, monkeypatch):
    def boom(name):
        raise KeyError("boom")

    monkeypatch.setattr(cli, "get_provider", boom)
    code = cli.main(_args(tmp_path, "compile", "--vault", str(vault), "--provider", "fake",
                          "--state", str(tmp_path / "state.json")))
    err = capsys.readouterr().err
    assert code == 2
    assert "KeyError" in err
    assert "予期しないエラー" in err


def test_env_file_is_loaded(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / "custom.env"
    env.write_text("GEMINI_API_KEY=dummy-key\n", encoding="utf-8")
    seen = {}

    def fake_get_provider(name):
        import os
        seen["key"] = os.environ.get("GEMINI_API_KEY")
        return FakeProvider(responses=[])

    monkeypatch.setattr(cli, "get_provider", fake_get_provider)
    vault = tmp_path / "v"
    (vault / "10_sources").mkdir(parents=True)
    cli.main(["compile", "--vault", str(vault), "--env-file", str(env), "--proposals", str(tmp_path / "p"),
              "--state", str(tmp_path / "s.json")])
    assert seen["key"] == "dummy-key"
