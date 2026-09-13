from vault_lint.vault.links import extract_wikilinks, parse_citations, strip_citations


def test_extract_wikilinks_returns_targets_without_anchor_or_alias():
    text = "a [[40_concepts/教師あり学習]] b [[x/y|別名]] c [[10_sources/機械学習#p2]]"
    assert extract_wikilinks(text) == ["40_concepts/教師あり学習", "x/y", "10_sources/機械学習"]


def test_parse_citations_only_matches_source_paragraph_form():
    text = "文。[[10_sources/機械学習#p2]] [[40_concepts/教師あり学習]] [[10_sources/foo.md#p12]]"
    cites = parse_citations(text)
    assert [(c.source_rel, c.paragraph) for c in cites] == [
        ("10_sources/機械学習.md", 2),
        ("10_sources/foo.md", 12),
    ]
    assert cites[0].raw == "[[10_sources/機械学習#p2]]"


def test_strip_citations_removes_only_citations():
    text = "文。[[10_sources/機械学習#p2]] [[40_concepts/教師あり学習]]"
    assert strip_citations(text) == "文。 [[40_concepts/教師あり学習]]"


def test_parse_citations_accepts_alias():
    text = "文である。[[10_sources/x#p1|出典]]"
    cites = parse_citations(text)
    assert [(c.source_rel, c.paragraph) for c in cites] == [("10_sources/x.md", 1)]
    assert cites[0].raw == "[[10_sources/x#p1|出典]]"
