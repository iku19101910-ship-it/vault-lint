"""compile → approve → lint を通しで走らせる統合テスト。

fixture の 20_summaries/機械学習の概要.md は意図的に uncited な文・壊れた出典を含む
（README のサンプルの元になっているノート）ため、lint 後の件数がそのまま0になるとは
限らない。ここでは「承認前後の差分」で検証する: 新規に書き込んだページはすべて出典
付きで描画されるので、uncited / broken_citation は承認によって増えてはならず、cited は
描画した文の数だけ増えるはずである。
"""
import shutil
from datetime import datetime
from pathlib import Path

from vault_lint.compile.apply import approve
from vault_lint.compile.runner import run_compile
from vault_lint.lint.runner import run_lint
from vault_lint.llm.provider import FakeProvider

FIXTURE = Path(__file__).parent / "fixtures" / "vault"
NOW = datetime(2026, 9, 14, 12, 0, 0)


def _good():
    return {
        "summary": {
            "title": "機械学習", "aliases": [], "summary_line": "概要",
            "sentences": [{"text": "機械学習はデータから規則性を学習する手法である。", "paragraphs": [1]}],
        },
        "pages": [
            {
                "kind": "concept", "title": "統計学", "aliases": [], "summary_line": "新しい概念",
                "existing_rel": None,
                "sentences": [{"text": "統計学と密接に関係する。", "paragraphs": [1]}],
            },
            {
                "kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "追記",
                "existing_rel": "40_concepts/教師あり学習.md",
                "sentences": [{"text": "正解ラベル付きのデータを用いる。", "paragraphs": [2]}],
            },
        ],
    }


def test_compile_approve_then_lint_increases_cited_without_new_uncited(tmp_path: Path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE, vault)
    (vault / "90_system" / "log.md").write_text("# Log\n", encoding="utf-8")

    before = run_lint(vault, tmp_path / "reports_before")

    rep = run_compile(vault, FakeProvider(responses=[_good()]), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created and not rep.skipped
    proposal_id = rep.created[0]

    written = approve(
        vault, tmp_path / "proposals", proposal_id, tmp_path / "state.json", tmp_path / "decisions.jsonl",
        date="2026-09-14",
    )
    # summary（新規）+ concept 統計学（新規）+ concept 教師あり学習（追記）の3ページ
    assert set(written) == {"20_summaries/機械学習.md", "40_concepts/統計学.md", "40_concepts/教師あり学習.md"}

    after = run_lint(vault, tmp_path / "reports_after")

    rendered_sentence_count = 3  # summary 1文 + 新規concept 1文 + 追記concept 1文
    assert after.counts.get("parse_error", 0) == 0
    assert after.counts.get("uncited", 0) == before.counts.get("uncited", 0)
    assert after.counts.get("broken_citation", 0) == before.counts.get("broken_citation", 0)
    assert after.counts.get("cited", 0) - before.counts.get("cited", 0) == rendered_sentence_count
    assert after.counts.get("cited", 0) >= 3
