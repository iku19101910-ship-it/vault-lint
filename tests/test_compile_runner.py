import shutil
from datetime import datetime
from pathlib import Path

import pytest

from vault_lint.compile.proposals import list_proposals, load_rendered
from vault_lint.compile.runner import run_compile
from vault_lint.llm.provider import FakeProvider

FIXTURE = Path(__file__).parent / "fixtures" / "vault"
NOW = datetime(2026, 9, 14, 12, 0, 0)


def _vault(tmp_path: Path) -> Path:
    dst = tmp_path / "vault"
    shutil.copytree(FIXTURE, dst)
    (dst / "00_inbox").mkdir()
    (dst / "00_inbox" / "メモ.md").write_text("メモ\n", encoding="utf-8")
    return dst


def _good():
    return {
        "summary": {"title": "機械学習の要約", "aliases": [], "summary_line": "概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [{"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き",
                   "existing_rel": "40_concepts/教師あり学習.md",
                   "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]}],
    }


def test_compile_creates_proposal_for_changed_source(tmp_path: Path):
    vault = _vault(tmp_path)
    provider = FakeProvider(responses=[_good()])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == ("20260914-120000_機械学習",)
    assert rep.skipped == ()
    assert rep.inbox_count == 1
    props = list_proposals(tmp_path / "proposals")
    assert len(props) == 1
    p = props[0]
    assert p.source_rel == "10_sources/機械学習.md"
    assert [pg.target_rel for pg in p.pages] == ["20_summaries/機械学習.md", "40_concepts/教師あり学習.md"]
    assert p.pages[0].is_append is False and p.pages[1].is_append is True
    assert "40_concepts/教師あり学習.md" in p.base_hashes
    rendered = load_rendered(tmp_path / "proposals", p)
    assert "[[10_sources/機械学習#p1]]" in rendered["20_summaries/機械学習.md"]
    assert "p1: 機械学習は" in provider.calls[0]
    assert "40_concepts/教師あり学習.md" in provider.calls[0]
    assert not (vault / "20_summaries" / "機械学習.md").exists()  # vault には書かない


def test_compile_retries_once_then_skips(tmp_path: Path):
    vault = _vault(tmp_path)
    bad = _good()
    bad["summary"]["sentences"][0]["paragraphs"] = [99]
    provider = FakeProvider(responses=[bad, bad])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == ()
    assert len(rep.skipped) == 1 and rep.skipped[0][0] == "10_sources/機械学習.md" and "p99" in rep.skipped[0][1]
    assert len(provider.calls) == 2


def test_compile_retry_succeeds_on_second_call(tmp_path: Path):
    vault = _vault(tmp_path)
    bad = _good()
    bad["summary"]["sentences"] = []
    provider = FakeProvider(responses=[bad, _good()])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert len(rep.created) == 1 and len(provider.calls) == 2


def test_compile_skips_sources_already_in_state_unless_force(tmp_path: Path):
    vault = _vault(tmp_path)
    from vault_lint.compile.state import file_hash, save_state
    save_state(tmp_path / "state.json", {"sources": {"10_sources/機械学習.md": file_hash(vault / "10_sources" / "機械学習.md")}})
    rep = run_compile(vault, FakeProvider(), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == () and rep.skipped == ()
    rep = run_compile(vault, FakeProvider(responses=[_good()]), tmp_path / "proposals", tmp_path / "state.json", force=True, now=NOW)
    assert len(rep.created) == 1


def test_compile_only_one_source(tmp_path: Path):
    vault = _vault(tmp_path)
    (vault / "10_sources" / "別の資料.md").write_text("段落。\n", encoding="utf-8")
    provider = FakeProvider(responses=[_good()])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", only="10_sources/機械学習.md", now=NOW)
    assert rep.created == ("20260914-120000_機械学習",)
    assert len(provider.calls) == 1


def test_compile_proposal_id_collision_is_skipped_not_raised(tmp_path: Path):
    vault = _vault(tmp_path)
    proposals_dir = tmp_path / "proposals"
    collided = proposals_dir / "20260914-120000_機械学習"
    collided.mkdir(parents=True)
    (collided / "manifest.json").write_text("{}", encoding="utf-8")
    provider = FakeProvider(responses=[_good()])
    rep = run_compile(vault, provider, proposals_dir, tmp_path / "state.json", now=NOW)
    assert rep.created == ()
    assert len(rep.skipped) == 1
    assert rep.skipped[0][0] == "10_sources/機械学習.md"
    assert "提案IDが衝突しました" in rep.skipped[0][1]
    assert "20260914-120000_機械学習" in rep.skipped[0][1]


def test_compile_provider_runtime_error_is_skipped_not_raised(tmp_path: Path):
    vault = _vault(tmp_path)
    rep = run_compile(vault, FakeProvider(responses=[]), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == ()
    assert "応答が尽きました" in rep.skipped[0][1]


def test_compile_only_rejects_paths_outside_10_sources(tmp_path: Path):
    vault = _vault(tmp_path)
    with pytest.raises(ValueError, match="10_sources"):
        run_compile(vault, FakeProvider(), tmp_path / "proposals", tmp_path / "state.json",
                    only="20_summaries/x.md", now=NOW)


def test_compile_only_rejects_dotdot_segments(tmp_path: Path):
    vault = _vault(tmp_path)
    with pytest.raises(ValueError, match="10_sources"):
        run_compile(vault, FakeProvider(), tmp_path / "proposals", tmp_path / "state.json",
                    only="10_sources/../secrets.md", now=NOW)


def test_compile_skips_source_that_vanishes_before_base_hash_computation(tmp_path: Path, monkeypatch):
    vault = _vault(tmp_path)
    from vault_lint.compile import runner as runner_mod

    real_file_hash = runner_mod.file_hash

    def flaky(path):
        p = Path(path)
        if p.name == "教師あり学習.md":
            raise FileNotFoundError(f"消えました: {p}")
        return real_file_hash(path)

    monkeypatch.setattr(runner_mod, "file_hash", flaky)
    provider = FakeProvider(responses=[_good()])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == ()
    assert len(rep.skipped) == 1
    assert rep.skipped[0][0] == "10_sources/機械学習.md"
    assert "消えました" in rep.skipped[0][1]
