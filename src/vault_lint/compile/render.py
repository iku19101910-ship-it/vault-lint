from __future__ import annotations

from pathlib import Path

import yaml

from vault_lint.compile.types import CitedSentence, PageDraft


def _source_stem(source_rel: str) -> str:
    return Path(source_rel).stem


def _source_link(source_rel: str) -> str:
    """引用に使う資料へのリンク先。source_rel から拡張子 .md を外しただけの完全なパス
    （stemだけだとネストした資料（例: 10_sources/2026/x.md）の出典が壊れるため）。"""
    return source_rel[:-3] if source_rel.endswith(".md") else source_rel


def render_sentences(sentences: tuple[CitedSentence, ...], source_rel: str) -> str:
    link = _source_link(source_rel)
    lines = []
    for s in sentences:
        marks = "".join(f"[[{link}#p{n}]]" for n in s.paragraphs)
        lines.append(f"{s.text}{marks}")
    return "\n".join(lines)


def render_new_page(draft: PageDraft, source_rel: str, date: str) -> str:
    fm = {
        "type": draft.kind,
        "status": "draft",
        "created": date,
        "updated": date,
        "sources": [f"[[{_source_link(source_rel)}]]"],
        "tags": [],
    }
    if draft.aliases:
        fm["aliases"] = list(draft.aliases)
    front = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).rstrip("\n")
    body = render_sentences(draft.sentences, source_rel)
    return f"---\n{front}\n---\n# {draft.title}\n\n{body}\n"


def render_append_fragment(draft: PageDraft, source_rel: str, date: str) -> str:
    body = render_sentences(draft.sentences, source_rel)
    return f"\n## {_source_stem(source_rel)} より（{date}）\n\n{body}\n"
