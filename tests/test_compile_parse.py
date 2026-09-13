from pathlib import Path

import pytest

from vault_lint.compile.parse import parse_response, sanitize_filename
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _ok():
    return {
        "summary": {"title": "機械学習の要約", "aliases": ["ML summary"], "summary_line": "機械学習の概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [
            {"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き学習",
             "existing_rel": "40_concepts/教師あり学習.md", "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]},
            {"kind": "entity", "title": "架空/人物:A", "aliases": ["A氏"], "summary_line": "人物",
             "existing_rel": None, "sentences": [{"text": "登場する。", "paragraphs": [3]}]},
        ],
    }


def test_parse_ok_maps_to_drafts_with_targets():
    v = Vault(FIXTURE)
    drafts = parse_response(_ok(), "10_sources/機械学習.md", paragraph_count=3, vault=v)
    assert [d.kind for d in drafts] == ["summary", "concept", "entity"]
    assert drafts[0].target_rel == "20_summaries/機械学習.md" and not drafts[0].is_append
    assert drafts[1].target_rel == "40_concepts/教師あり学習.md" and drafts[1].is_append
    assert drafts[2].target_rel == "30_entities/架空_人物_A.md" and not drafts[2].is_append
    assert drafts[2].sentences[0].paragraphs == (3,)


def test_parse_rejects_out_of_range_paragraph():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["paragraphs"] = [9]
    with pytest.raises(ValueError, match="p9"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_parse_rejects_sentence_without_citation_and_empty_text():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["paragraphs"] = []
    with pytest.raises(ValueError, match="出典"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)
    bad = _ok()
    bad["pages"][0]["sentences"][0]["text"] = "  "
    with pytest.raises(ValueError, match="空"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_parse_existing_rel_that_does_not_exist_becomes_new_page():
    v = Vault(FIXTURE)
    d = _ok()
    d["pages"][0]["existing_rel"] = "40_concepts/ない.md"
    drafts = parse_response(d, "10_sources/機械学習.md", 3, v)
    assert drafts[1].target_rel == "40_concepts/教師あり学習.md"
    assert drafts[1].is_append is True  # 同名ページが実在するので追記になる


def test_parse_rejects_duplicate_target_rel_within_response():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["pages"][0]["kind"] = "concept"
    bad["pages"][0]["title"] = "A/B"
    bad["pages"][0]["existing_rel"] = None
    bad["pages"][1]["kind"] = "concept"
    bad["pages"][1]["title"] = "A_B"
    bad["pages"][1]["existing_rel"] = None
    with pytest.raises(ValueError, match="同じファイルになります"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_sanitize_filename():
    assert sanitize_filename('a/b\\c:d*e?f"g<h>i|j') == "a_b_c_d_e_f_g_h_i_j"
    assert sanitize_filename("  空白  ") == "空白"


def test_sanitize_filename_rejects_windows_reserved_names_case_insensitively():
    assert sanitize_filename("CON") == "CON_page"
    assert sanitize_filename("con") == "con_page"
    assert sanitize_filename("LPT1") == "LPT1_page"
    assert sanitize_filename("com9") == "com9_page"
    assert sanitize_filename("普通のタイトル") == "普通のタイトル"


def test_sanitize_filename_strips_trailing_dots_and_spaces():
    assert sanitize_filename("題名... ") == "題名"
    assert sanitize_filename("   ") == "_page"


def test_sentence_text_rejects_newline():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["text"] = "一文目。\n二文目。"
    with pytest.raises(ValueError, match="改行"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


@pytest.mark.parametrize(
    "text",
    ["# 見出し", "> 引用", "- 箇条書き", "* 箇条書き", "| 表 |", "```コード```"],
)
def test_sentence_text_rejects_markdown_prefixes(text):
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["text"] = text
    with pytest.raises(ValueError):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_sentence_text_rejects_wikilink():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["text"] = "詳細は[[40_concepts/教師あり学習]]を見よ。"
    with pytest.raises(ValueError):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_sentence_text_rejects_multiple_sentences():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["text"] = "一文目。二文目。"
    with pytest.raises(ValueError):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_sentence_text_accepts_single_sentence():
    v = Vault(FIXTURE)
    ok = _ok()
    ok["summary"]["sentences"][0]["text"] = "これは1文だけです。"
    parse_response(ok, "10_sources/機械学習.md", 3, v)


def test_sentence_text_accepts_sentence_with_quoted_period():
    v = Vault(FIXTURE)
    ok = _ok()
    ok["summary"]["sentences"][0]["text"] = "彼は「これは正しい。」と言った。"
    parse_response(ok, "10_sources/機械学習.md", 3, v)


def test_sentence_text_accepts_sentence_with_latin_initial():
    v = Vault(FIXTURE)
    ok = _ok()
    ok["summary"]["sentences"][0]["text"] = "局所外れ値因子法はMarkus M. Breunigらが提案した。"
    parse_response(ok, "10_sources/機械学習.md", 3, v)
