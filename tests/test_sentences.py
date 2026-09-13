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


def test_does_not_split_inside_japanese_quotes():
    body = "彼は「これは正しい。」と言った。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["彼は「これは正しい。」と言った。"]


def test_does_not_split_inside_japanese_quotes_with_trailing_citation():
    body = "彼は「これでいいのか？」と尋ねた。[[10_sources/s#p1]]\n"
    s = split_sentences(body, body_offset=1)
    assert len(s) == 1
    assert s[0].text == "彼は「これでいいのか？」と尋ねた。"
    assert s[0].citations[0].paragraph == 1


def test_splits_between_separate_quoted_sentences():
    body = "『Aである。』と『Bである。』を比較した。次の文。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["『Aである。』と『Bである。』を比較した。", "次の文。"]


def test_does_not_split_inside_japanese_parens():
    body = "注（詳細は後述。）を付けた。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["注（詳細は後述。）を付けた。"]


def test_unmatched_opener_does_not_mask():
    body = "「開いたまま。次の文。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["「開いたまま。", "次の文。"]


def test_does_not_split_on_latin_initial_period():
    body = "局所外れ値因子法はMarkus M. Breunigらが2000年に提案した。\n"
    s = split_sentences(body, body_offset=1)
    assert len(s) == 1


def test_does_not_split_on_chained_latin_initials():
    body = "J. R. R. Tolkienが書いた。次の文。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["J. R. R. Tolkienが書いた。", "次の文。"]


def test_does_not_split_on_eg_abbreviation():
    body = "This uses e.g. gradient descent. Next one.\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["This uses e.g. gradient descent.", "Next one."]


def test_does_not_split_on_dr_abbreviation():
    body = "Dr. Smith proposed it. It works.\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["Dr. Smith proposed it.", "It works."]


def test_english_period_before_extension_still_splits_correctly():
    body = "See file.md here. Next one.\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["See file.md here.", "Next one."]


def test_number_before_period_is_still_a_terminator():
    body = "Version 2. Then.\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["Version 2.", "Then."]
