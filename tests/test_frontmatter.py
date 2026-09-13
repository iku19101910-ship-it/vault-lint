from vault_lint.vault.frontmatter import split_frontmatter


def test_splits_frontmatter_and_body_with_offset():
    text = "---\ntype: summary\ntags: [a]\n---\n# 見出し\n本文\n"
    fm, body, offset = split_frontmatter(text)
    assert fm == {"type": "summary", "tags": ["a"]}
    assert body == "# 見出し\n本文\n"
    assert offset == 5


def test_no_frontmatter_returns_empty_dict_and_offset_1():
    fm, body, offset = split_frontmatter("# 見出し\n本文\n")
    assert fm == {}
    assert body == "# 見出し\n本文\n"
    assert offset == 1


def test_invalid_yaml_raises_with_reason():
    import pytest
    with pytest.raises(ValueError, match="frontmatter"):
        split_frontmatter("---\ntype: [unclosed\n---\nbody\n")


def test_unterminated_frontmatter_raises():
    import pytest
    with pytest.raises(ValueError, match="閉じていません"):
        split_frontmatter("---\ntype: summary\n# 本文\n")
