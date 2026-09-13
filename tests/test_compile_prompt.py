from vault_lint.compile.prompt import RESPONSE_SCHEMA, build_prompt
from vault_lint.models import Paragraph


def test_build_prompt_contains_numbered_paragraphs_and_existing_pages():
    ps = [Paragraph(1, "一つ目。"), Paragraph(2, "二つ目。")]
    existing = [("40_concepts/教師あり学習.md", "教師あり学習", ("Supervised Learning",))]
    p = build_prompt("10_sources/機械学習.md", ps, existing)
    assert "p1: 一つ目。" in p
    assert "p2: 二つ目。" in p
    assert "40_concepts/教師あり学習.md" in p
    assert "Supervised Learning" in p
    assert "10_sources/機械学習.md" in p


def test_schema_requires_summary_and_pages():
    assert set(RESPONSE_SCHEMA["required"]) == {"summary", "pages"}
    assert RESPONSE_SCHEMA["properties"]["pages"]["items"]["properties"]["kind"]["enum"] == ["entity", "concept"]


def test_schema_pages_has_item_count_bounds():
    pages = RESPONSE_SCHEMA["properties"]["pages"]
    assert pages["minItems"] == 1
    assert pages["maxItems"] == 8


def test_schema_properties_have_descriptions():
    sentence = RESPONSE_SCHEMA["properties"]["summary"]["properties"]["sentences"]["items"]
    assert sentence["properties"]["text"]["description"]
    assert sentence["properties"]["paragraphs"]["description"]
    page_items = RESPONSE_SCHEMA["properties"]["pages"]["items"]["properties"]
    assert page_items["title"]["description"]
    assert page_items["kind"]["description"]
    assert page_items["existing_rel"]["description"]
    assert RESPONSE_SCHEMA["properties"]["summary"]["description"]
    assert RESPONSE_SCHEMA["properties"]["pages"]["description"]
