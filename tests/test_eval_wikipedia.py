from pathlib import Path

from vault_lint.eval.wikipedia import article_to_markdown, fetch_category, fetch_extract, list_category_members
from vault_lint.vault.frontmatter import split_frontmatter
from vault_lint.vault.paragraphs import split_paragraphs


def _fake_fetch_factory(pages: dict[str, str], members: list[str]):
    calls = []

    def fetch(params: dict) -> dict:
        calls.append(params)
        if params.get("list") == "categorymembers":
            assert params["cmtitle"].startswith("Category:")
            if "cmcontinue" not in params:
                return {"query": {"categorymembers": [{"title": t} for t in members[:2]]}, "continue": {"cmcontinue": "x"}}
            return {"query": {"categorymembers": [{"title": t} for t in members[2:]]}}
        if params.get("prop") == "extracts":
            t = params["titles"]
            return {"query": {"pages": [{"title": t, "extract": pages[t]}]}}
        raise AssertionError(params)

    return fetch, calls


def test_list_category_members_follows_continue_and_limits():
    fetch, _ = _fake_fetch_factory({}, ["A", "B", "C", "D"])
    assert list_category_members("機械学習", 3, fetch=fetch) == ["A", "B", "C"]


def test_fetch_extract():
    fetch, _ = _fake_fetch_factory({"A": "本文。\n\n== 節 ==\n二段落目。"}, [])
    text, title = fetch_extract("A", fetch=fetch)
    assert title == "A" and text.startswith("本文。")


def test_article_to_markdown_has_license_frontmatter_and_paragraphs():
    md = article_to_markdown("A", "本文。\n\n== 節 ==\n二段落目。", "https://ja.wikipedia.org/wiki/A", "2026-09-14", "機械学習")
    fm, body, _ = split_frontmatter(md)
    assert fm["type"] == "source" and fm["license"] == "CC BY-SA 4.0" and fm["source_url"].endswith("/A")
    assert fm["tags"] == ["wikipedia", "機械学習"]
    assert "## 節" in body
    ps = split_paragraphs(md)
    assert [p.text for p in ps] == ["本文。", "二段落目。"]


def test_article_to_markdown_tags_use_the_given_category():
    md = article_to_markdown("A", "本文。", "https://ja.wikipedia.org/wiki/A", "2026-09-14", "統計学")
    fm, _, _ = split_frontmatter(md)
    assert fm["tags"] == ["wikipedia", "統計学"]


def test_fetch_category_writes_files_and_skips_short_and_existing(tmp_path: Path):
    long_text = "長い本文。" * 200
    fetch, _ = _fake_fetch_factory({"A": long_text, "B": "短い。", "C/D": long_text}, ["A", "B", "C/D"])
    result = fetch_category("機械学習", 10, tmp_path, "2026-09-14", fetch=fetch)
    names = sorted(p.name for p in result.written)
    assert names == ["A.md", "C_D.md"]
    assert result.skipped_short == 1 and result.skipped_existing == 0 and result.skipped_collision == 0
    assert (tmp_path / "10_sources" / "A.md").exists()
    again = fetch_category("機械学習", 10, tmp_path, "2026-09-14", fetch=fetch)
    assert again.written == () and again.skipped_existing == 2


def test_fetch_category_counts_filename_collisions(tmp_path: Path):
    long_text = "長い本文。" * 200
    # サニタイズ後に同じファイル名へ衝突する2つの記事名
    fetch, _ = _fake_fetch_factory({"C/D": long_text, "C_D": long_text}, ["C/D", "C_D"])
    result = fetch_category("機械学習", 10, tmp_path, "2026-09-14", fetch=fetch)
    assert len(result.written) == 1 and result.skipped_collision == 1
