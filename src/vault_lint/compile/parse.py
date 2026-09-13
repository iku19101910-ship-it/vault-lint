from __future__ import annotations

import re
from pathlib import Path

from vault_lint.compile.types import KIND_FOLDER, CitedSentence, PageDraft
from vault_lint.vault.repo import Vault

_BAD_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_filename(title: str) -> str:
    return _BAD_CHARS.sub("_", title).strip()


def _sentences(items: object, where: str, paragraph_count: int) -> tuple[CitedSentence, ...]:
    if not isinstance(items, list) or not items:
        raise ValueError(f"{where}: sentences が空です")
    out = []
    for i, s in enumerate(items):
        text = str(s.get("text", "")).strip() if isinstance(s, dict) else ""
        if not text:
            raise ValueError(f"{where}: {i + 1}文目の text が空です")
        paras = s.get("paragraphs") if isinstance(s, dict) else None
        if not isinstance(paras, list) or not paras:
            raise ValueError(f"{where}: 「{text[:20]}」に出典の段落番号がありません")
        nums = []
        for n in paras:
            if not isinstance(n, int) or not 1 <= n <= paragraph_count:
                raise ValueError(f"{where}: 段落 p{n} は存在しません（資料は {paragraph_count} 段落）")
            nums.append(n)
        out.append(CitedSentence(text=text, paragraphs=tuple(dict.fromkeys(nums))))
    return tuple(out)


def _aliases(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(a).strip() for a in value if str(a).strip())


def _resolve_target(kind: str, title: str, existing_rel: object, vault: Vault) -> tuple[str, bool]:
    if isinstance(existing_rel, str) and existing_rel and vault.exists(existing_rel):
        return existing_rel, True
    rel = f"{KIND_FOLDER[kind]}/{sanitize_filename(title)}.md"
    return rel, vault.exists(rel)


def parse_response(data: dict, source_rel: str, paragraph_count: int, vault: Vault) -> list[PageDraft]:
    if not isinstance(data, dict) or "summary" not in data or "pages" not in data:
        raise ValueError("応答に summary / pages がありません")
    summary = data["summary"]
    if not isinstance(summary, dict) or not str(summary.get("title", "")).strip():
        raise ValueError("summary の title が空です")
    stem = Path(source_rel).stem
    drafts = [
        PageDraft(
            kind="summary",
            title=str(summary["title"]).strip(),
            aliases=_aliases(summary.get("aliases")),
            summary_line=str(summary.get("summary_line", "")).strip(),
            sentences=_sentences(summary.get("sentences"), "summary", paragraph_count),
            target_rel=f"{KIND_FOLDER['summary']}/{sanitize_filename(stem)}.md",
            is_append=vault.exists(f"{KIND_FOLDER['summary']}/{sanitize_filename(stem)}.md"),
        )
    ]
    pages = data["pages"]
    if not isinstance(pages, list):
        raise ValueError("pages が配列ではありません")
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            raise ValueError(f"pages[{i}] が不正です")
        kind = page.get("kind")
        if kind not in ("entity", "concept"):
            raise ValueError(f"pages[{i}] の kind が不正です: {kind}")
        title = str(page.get("title", "")).strip()
        if not title:
            raise ValueError(f"pages[{i}] の title が空です")
        target_rel, is_append = _resolve_target(kind, title, page.get("existing_rel"), vault)
        drafts.append(
            PageDraft(
                kind=kind,
                title=title,
                aliases=_aliases(page.get("aliases")),
                summary_line=str(page.get("summary_line", "")).strip(),
                sentences=_sentences(page.get("sentences"), f"pages[{i}] {title}", paragraph_count),
                target_rel=target_rel,
                is_append=is_append,
            )
        )
    seen: set[str] = set()
    for d in drafts:
        if d.target_rel in seen:
            raise ValueError(f"複数のページが同じファイルになります: {d.target_rel}")
        seen.add(d.target_rel)
    return drafts
