from __future__ import annotations

from vault_lint.models import Paragraph

_SENTENCE = {
    "type": "object",
    "properties": {
        "text": {
            "type": "string",
            "description": "資料の内容だけからなる日本語の1文。改行・Markdown記法・wikilink・複数文を含めない。",
        },
        "paragraphs": {
            "type": "array",
            "items": {"type": "integer"},
            "description": "この文の根拠となる資料の段落番号（1始まり）。1つ以上。",
        },
    },
    "required": ["text", "paragraphs"],
}
_PAGE_COMMON = {
    "title": {"type": "string", "description": "ページのタイトル。"},
    "aliases": {
        "type": "array",
        "items": {"type": "string"},
        "description": "日本語・英語の別名（無ければ空配列）。",
    },
    "summary_line": {"type": "string", "description": "目次に載せる一行説明（40字以内）。"},
    "sentences": {
        "type": "array",
        "items": _SENTENCE,
        "description": "このページの本文を構成する、出典付きの文の並び。",
    },
}
RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "summary": {
            "type": "object",
            "properties": dict(_PAGE_COMMON),
            "required": list(_PAGE_COMMON),
            "description": "資料全体の要約ページ。",
        },
        "pages": {
            "type": "array",
            "minItems": 1,
            "maxItems": 8,
            "description": "資料に登場する重要な人物・組織・製品（entity）と概念・手法・テーマ（concept）のページ。3〜8件。",
            "items": {
                "type": "object",
                "properties": {
                    **_PAGE_COMMON,
                    "kind": {"type": "string", "enum": ["entity", "concept"], "description": "ページの種別。"},
                    "existing_rel": {
                        "type": "string",
                        "nullable": True,
                        "description": "既存ページ一覧に同じ対象があればその rel、無ければ null。",
                    },
                },
                "required": [*_PAGE_COMMON, "kind", "existing_rel"],
            },
        },
    },
    "required": ["summary", "pages"],
}

_INSTRUCTIONS = """あなたは個人の知識ベース（Obsidian Vault）の編纂者です。以下の資料を読み、JSON で次を返してください。

1. summary: 資料全体の要約ページ。
2. pages: 資料に登場する重要な人物・組織・製品（kind=entity）と、概念・手法・テーマ（kind=concept）のページ。3〜8件。

規則:
- すべての文（sentences[].text）は資料の内容だけから書き、必ず根拠となる段落番号を paragraphs に1つ以上入れる。
- 資料に書かれていないことを書かない。推測や一般知識を足さない。
- 各 text は、そのまま1行としてそのまま描画され、行末に出典印（[[...]]）が自動で付け足される。
  そのため text 自体には、改行・Markdown記法（見出し #、引用 >、箇条書き - / *、表 |、コードフェンス ```）・
  wikilink（[[...]]）を含めてはならず、日本語の1文だけを入れる（1つの text に複数の文を入れない）。
- 既存ページ一覧に同じ対象があれば、その rel を existing_rel に入れる（別名も見る）。無ければ null。
- aliases には日本語と英語の別名を入れる（無ければ空配列）。
- summary_line は目次に載せる一行説明（40字以内）。
"""


def build_prompt(
    source_rel: str,
    paragraphs: list[Paragraph],
    existing_pages: list[tuple[str, str, tuple[str, ...]]],
) -> str:
    numbered = "\n".join(f"p{p.index}: {p.text}" for p in paragraphs)
    if existing_pages:
        existing = "\n".join(
            f"- {rel} | {title}" + (f" | 別名: {', '.join(aliases)}" if aliases else "")
            for rel, title, aliases in existing_pages
        )
    else:
        existing = "（まだありません）"
    return (
        f"{_INSTRUCTIONS}\n"
        f"## 資料: {source_rel}\n\n{numbered}\n\n"
        f"## 既存ページ一覧（rel | タイトル | 別名）\n{existing}\n"
    )
