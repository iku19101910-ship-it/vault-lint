import json
import shutil
from pathlib import Path

from vault_lint import cli
from vault_lint.llm.provider import FakeProvider

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _vault(tmp_path: Path) -> Path:
    dst = tmp_path / "v"
    shutil.copytree(FIXTURE, dst)
    (dst / "10_sources" / "統計.md").write_text("---\ntype: source\n---\n# 統計\n\n平均は2000年に定義された。\n\n分散もある。\n", encoding="utf-8")
    (dst / "20_summaries" / "統計の要約.md").write_text("---\ntype: summary\n---\n# 統計の要約\n\n平均は2000年に定義された。[[10_sources/統計#p1]]\n", encoding="utf-8")
    return dst


def test_fetch_uses_injected_fetch(tmp_path: Path, monkeypatch, capsys):
    long_text = "本文。" * 300
    monkeypatch.setattr(cli, "urlopen_json", lambda params: (
        {"query": {"categorymembers": [{"title": "A"}]}} if params.get("list") == "categorymembers"
        else {"query": {"pages": [{"title": "A", "extract": long_text}]}}))
    code = cli.main(["eval", "fetch", "--category", "機械学習", "--limit", "1", "--out", str(tmp_path / "ev"), "--date", "2026-09-14"])
    assert code == 0 and "取得: 1" in capsys.readouterr().out
    assert (tmp_path / "ev" / "10_sources" / "A.md").exists()


def test_candidates_perturb_run_flow(tmp_path: Path, monkeypatch, capsys):
    vault = _vault(tmp_path)
    labels = tmp_path / "labels.jsonl"
    assert cli.main(["eval", "candidates", "--vault", str(vault), "--out", str(labels)]) == 0
    n = len(labels.read_text(encoding="utf-8").splitlines())
    assert n >= 1
    assert cli.main(["eval", "candidates", "--vault", str(vault), "--out", str(labels)]) == 2  # 既存を拒否
    assert cli.main(["eval", "perturb", "--vault", str(vault), "--labels", str(labels), "--seed", "1"]) == 0
    assert len(labels.read_text(encoding="utf-8").splitlines()) > n
    assert cli.main(["eval", "perturb", "--vault", str(vault), "--labels", str(labels)]) == 2  # 二重摂動を拒否
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[{"verdict": "no", "reason": ""}] * 100, dim=4))
    monkeypatch.setattr(cli, "_load_env", lambda env_file: None)  # 実物の .env を読み込ませない
    code = cli.main(["eval", "run", "--vault", str(vault), "--labels", str(labels), "--methods", "llm",
                     "--provider", "fake", "--out", str(tmp_path / "out"), "--date", "2026-09-14"])
    out = capsys.readouterr().out
    assert code == 0 and "| llm |" in out
    assert (tmp_path / "out" / "eval_2026-09-14.json").exists()


def test_eval_run_rejects_empty_methods(tmp_path: Path, monkeypatch, capsys):
    vault = _vault(tmp_path)
    labels = tmp_path / "labels.jsonl"
    assert cli.main(["eval", "candidates", "--vault", str(vault), "--out", str(labels)]) == 0
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(dim=4))
    monkeypatch.setattr(cli, "_load_env", lambda env_file: None)
    code = cli.main(["eval", "run", "--vault", str(vault), "--labels", str(labels), "--methods", "  ",
                     "--provider", "fake", "--out", str(tmp_path / "out")])
    assert code == 2
    assert "--methods" in capsys.readouterr().err
