from pathlib import Path

from vault_lint.vault.paragraphs import split_paragraphs

FIXTURE = Path(__file__).parent / "fixtures" / "vault" / "10_sources" / "機械学習.md"


def test_numbers_paragraphs_skipping_frontmatter_and_heading_only_blocks():
    ps = split_paragraphs(FIXTURE.read_text(encoding="utf-8"))
    assert [p.index for p in ps] == [1, 2, 3]
    assert ps[0].text.startswith("機械学習は、")
    assert ps[1].text.startswith("教師あり学習では")
    assert ps[2].text.startswith("教師なし学習では")


def test_multiline_block_is_joined_with_newline():
    ps = split_paragraphs("一行目。\n二行目。\n\n次。\n")
    assert ps[0].text == "一行目。\n二行目。"
    assert ps[1].text == "次。"


def test_hashtag_line_is_not_heading_and_becomes_p1():
    ps = split_paragraphs("#tag のタグ行\n\n本文。\n")
    assert [p.index for p in ps] == [1, 2]
    assert ps[0].text == "#tag のタグ行"


def test_fenced_code_block_is_one_indivisible_block():
    text = (
        "前置き。\n"
        "\n"
        "```\n"
        "code line 1\n"
        "\n"
        "code line 2\n"
        "```\n"
        "\n"
        "後書き。\n"
    )
    ps = split_paragraphs(text)
    assert [p.index for p in ps] == [1, 2, 3]
    assert ps[0].text == "前置き。"
    assert ps[1].text.startswith("```")
    assert "code line 1" in ps[1].text
    assert "code line 2" in ps[1].text
    assert ps[2].text == "後書き。"


def test_fixture_source_paragraph_numbers_are_pinned():
    ps = split_paragraphs(FIXTURE.read_text(encoding="utf-8"))
    assert [p.text[:10] for p in ps] == [
        "機械学習は、データか",
        "教師あり学習では、正",
        "教師なし学習では、ラ",
    ]
