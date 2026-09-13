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
