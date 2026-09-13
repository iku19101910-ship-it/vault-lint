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
