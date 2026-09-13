from vault_lint.compile.render import render_append_fragment, render_new_page, render_sentences
from vault_lint.compile.types import CitedSentence, PageDraft
from vault_lint.vault.frontmatter import split_frontmatter
from vault_lint.vault.sentences import split_sentences


def _draft(kind="concept", is_append=False):
    return PageDraft(
        kind=kind, title="教師あり学習", aliases=("Supervised Learning",), summary_line="ラベル付き学習",
        sentences=(CitedSentence("正解ラベルを使う。", (2,)), CitedSentence("回帰と分類がある。", (2, 3))),
        target_rel="40_concepts/教師あり学習.md", is_append=is_append,
    )


def test_render_sentences_one_per_line_with_citations():
    s = render_sentences(_draft().sentences, "10_sources/機械学習.md")
    assert s.split("\n") == [
        "正解ラベルを使う。[[10_sources/機械学習#p2]]",
        "回帰と分類がある。[[10_sources/機械学習#p2]][[10_sources/機械学習#p3]]",
    ]


def test_render_sentences_uses_full_source_path_for_nested_source():
    s = render_sentences(_draft().sentences, "10_sources/2026/機械学習.md")
    assert s.split("\n") == [
        "正解ラベルを使う。[[10_sources/2026/機械学習#p2]]",
        "回帰と分類がある。[[10_sources/2026/機械学習#p2]][[10_sources/2026/機械学習#p3]]",
    ]


def test_render_new_page_sources_entry_uses_full_source_path_for_nested_source():
    page = render_new_page(_draft(), "10_sources/2026/機械学習.md", "2026-09-14")
    fm, body, offset = split_frontmatter(page)
    assert fm["sources"] == ["[[10_sources/2026/機械学習]]"]
    # append heading and proposal-id style naming still use the stem only
    assert body.startswith("# 教師あり学習\n")


def test_render_new_page_has_schema_frontmatter_and_is_lint_clean():
    page = render_new_page(_draft(), "10_sources/機械学習.md", "2026-09-14")
    fm, body, offset = split_frontmatter(page)
    assert fm["type"] == "concept" and fm["status"] == "draft"
    assert fm["created"] == "2026-09-14" and fm["updated"] == "2026-09-14"
    assert fm["sources"] == ["[[10_sources/機械学習]]"]
    assert fm["aliases"] == ["Supervised Learning"]
    assert body.startswith("# 教師あり学習\n")
    sentences = split_sentences(body, offset)
    assert len(sentences) == 2 and all(s.citations for s in sentences)


def test_render_append_fragment():
    frag = render_append_fragment(_draft(is_append=True), "10_sources/機械学習.md", "2026-09-14")
    assert frag.startswith("\n## 機械学習 より（2026-09-14）\n\n")
    assert "正解ラベルを使う。[[10_sources/機械学習#p2]]" in frag
    assert frag.endswith("\n")
