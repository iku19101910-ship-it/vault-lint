from vault_lint.vault.frontmatter import merge_frontmatter, render_frontmatter, split_frontmatter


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


def test_render_frontmatter_wraps_yaml_in_delimiters():
    text = render_frontmatter({"type": "concept", "status": "draft"})
    assert text == "---\ntype: concept\nstatus: draft\n---\n"
    fm, body, offset = split_frontmatter(text + "本文\n")
    assert fm == {"type": "concept", "status": "draft"}
    assert body == "本文\n"


def test_merge_frontmatter_unions_aliases_preserving_order():
    existing = {"type": "concept", "aliases": ["A", "B"]}
    merged = merge_frontmatter(existing, aliases=("B", "C"), source_link="[[10_sources/x]]", updated="2026-09-14")
    assert merged["aliases"] == ["A", "B", "C"]
    assert merged["sources"] == ["[[10_sources/x]]"]
    assert merged["updated"] == "2026-09-14"
    assert merged["type"] == "concept"


def test_merge_frontmatter_appends_source_only_if_absent():
    existing = {"sources": ["[[10_sources/x]]"]}
    merged = merge_frontmatter(existing, aliases=(), source_link="[[10_sources/x]]", updated="2026-09-14")
    assert merged["sources"] == ["[[10_sources/x]]"]
    merged2 = merge_frontmatter(existing, aliases=(), source_link="[[10_sources/y]]", updated="2026-09-14")
    assert merged2["sources"] == ["[[10_sources/x]]", "[[10_sources/y]]"]


def test_merge_frontmatter_returns_new_dict_and_leaves_other_keys_untouched():
    existing = {"type": "concept", "status": "draft", "tags": ["x"]}
    merged = merge_frontmatter(existing, aliases=(), source_link="[[10_sources/x]]", updated="2026-09-14")
    assert merged is not existing
    assert existing == {"type": "concept", "status": "draft", "tags": ["x"]}
    assert merged["status"] == "draft" and merged["tags"] == ["x"]
