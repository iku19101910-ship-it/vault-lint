from vault_lint.vault.sentences import split_sentences


def test_splits_line_into_sentences_and_attaches_trailing_citations():
    body = "# 見出し\n\nAは甲。[[10_sources/s#p1]] Bは乙。\n"
    s = split_sentences(body, body_offset=5)
    assert [(x.text, x.line_no) for x in s] == [("Aは甲。", 7), ("Bは乙。", 7)]
    assert s[0].citations[0].paragraph == 1
    assert s[1].citations == ()


def test_skips_headings_code_blocks_and_strips_bullets():
    body = "- 箇条書き。\n```\ncode. here\n```\n> 引用だ。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["箇条書き。", "引用だ。"]


def test_line_without_terminator_is_one_sentence():
    body = "関連: [[40_concepts/教師あり学習]] と [[x]]\n"
    s = split_sentences(body, body_offset=1)
    assert len(s) == 1
    assert s[0].text.startswith("関連:")
    assert s[0].citations == ()


def test_english_period_only_splits_before_space_or_end():
    body = "See file.md here. Next one.\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["See file.md here.", "Next one."]


def test_does_not_split_inside_wikilink_alias():
    body = "彼は[[40_concepts/機械学習|これは。長い別名]]を使った。[[10_sources/x#p1]]\n"
    s = split_sentences(body, body_offset=1)
    assert len(s) == 1
    assert s[0].citations[0].source_rel == "10_sources/x.md"


def test_hashtag_is_not_treated_as_heading_and_is_one_sentence():
    body = "#機械学習 のタグ行。\n"
    s = split_sentences(body, body_offset=1)
    assert len(s) == 1
    assert s[0].text == "#機械学習 のタグ行。"


def test_table_rows_and_rules_never_become_sentences():
    body = "| a | b |\n|---|---|\n| c。 | d。 |\n---\n"
    s = split_sentences(body, body_offset=1)
    assert s == []


def test_mid_line_ordered_list_marker_is_not_a_sentence():
    body = "手順は次だ。1. まず測る。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["手順は次だ。", "まず測る。"]
