from vault_lint.vault.lines import is_heading, is_rule, is_table_row, iter_content_lines


def test_is_heading_requires_hash_and_whitespace():
    assert is_heading("# 見出し")
    assert is_heading("###### 見出し")
    assert not is_heading("#tag")
    assert not is_heading("####### 見出しすぎ")
    assert not is_heading("本文")


def test_is_table_row_checks_stripped_pipe_prefix():
    assert is_table_row("| a | b |")
    assert is_table_row("  | a | b |")
    assert not is_table_row("a | b")


def test_is_rule_matches_three_or_more_dashes_or_stars():
    assert is_rule("---")
    assert is_rule("***")
    assert is_rule("___")
    assert is_rule("  ----  ")
    assert not is_rule("--")
    assert not is_rule("- item")


def test_iter_content_lines_skips_fences_blanks_headings_tables_rules():
    body = (
        "# 見出し\n"
        "\n"
        "本文1。\n"
        "```\n"
        "code line\n"
        "```\n"
        "| a | b |\n"
        "|---|---|\n"
        "---\n"
        "本文2。\n"
    )
    result = list(iter_content_lines(body))
    assert [text for _, text in result] == ["本文1。", "本文2。"]
    # index is 0-based into body.split("\n")
    lines = body.split("\n")
    assert lines[result[0][0]] == "本文1。"
    assert lines[result[1][0]] == "本文2。"
