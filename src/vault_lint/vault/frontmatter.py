from __future__ import annotations

import yaml

_DELIM = "---"


def split_frontmatter(text: str) -> tuple[dict, str, int]:
    """先頭の --- ... --- を frontmatter として分離する。

    戻り値は (frontmatter, body, body_offset)。body_offset は本文1行目の行番号（1始まり）。
    frontmatter が無ければ ({}, text, 1)。YAML が壊れていれば ValueError。
    """
    lines = text.split("\n")
    if not lines or lines[0].strip() != _DELIM:
        return {}, text, 1
    for i in range(1, len(lines)):
        if lines[i].strip() == _DELIM:
            raw = "\n".join(lines[1:i])
            try:
                data = yaml.safe_load(raw) or {}
            except yaml.YAMLError as e:
                raise ValueError(f"frontmatter の YAML が不正です: {e}") from e
            if not isinstance(data, dict):
                raise ValueError("frontmatter は辞書である必要があります")
            body = "\n".join(lines[i + 1:])
            return data, body, i + 2
    raise ValueError("frontmatter が閉じていません")


def render_frontmatter(data: dict) -> str:
    """dict を `---` で囲んだ frontmatter テキストとして描画する。"""
    front = yaml.safe_dump(data, allow_unicode=True, sort_keys=False).rstrip("\n")
    return f"{_DELIM}\n{front}\n{_DELIM}\n"


def merge_frontmatter(
    existing: dict, *, aliases: tuple[str, ...], source_link: str, updated: str
) -> dict:
    """既存の frontmatter に新しい別名・出典・更新日を統合した新しい dict を返す（既存を変更しない）。

    - aliases: 既存 ∪ 新規（既存の順序を保ち、新規は既存に無いものだけ末尾に追加）
    - sources: 既存 + source_link（既に含まれていれば追加しない）
    - updated: 常に上書き
    - それ以外のキーはそのまま
    """
    merged = dict(existing)
    merged_aliases = list(existing.get("aliases") or [])
    for alias in aliases:
        if alias not in merged_aliases:
            merged_aliases.append(alias)
    if merged_aliases:
        merged["aliases"] = merged_aliases
    merged_sources = list(existing.get("sources") or [])
    if source_link not in merged_sources:
        merged_sources.append(source_link)
    merged["sources"] = merged_sources
    merged["updated"] = updated
    return merged
