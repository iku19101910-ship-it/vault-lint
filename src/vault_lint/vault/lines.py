from __future__ import annotations

import re
from collections.abc import Iterator

_HEADING_RE = re.compile(r"^#{1,6}(?:\s|$)")
_RULE_RE = re.compile(r"^[-*_]{3,}$")


def is_heading(line: str) -> bool:
    """`#{1,6}` の直後が空白（か行末）であるときだけ見出しとみなす（`#tag` は見出しではない）。"""
    return bool(_HEADING_RE.match(line.strip()))


def is_table_row(line: str) -> bool:
    return line.strip().startswith("|")


def is_rule(line: str) -> bool:
    return bool(_RULE_RE.match(line.strip()))


def count_fences(body: str) -> int:
    return sum(1 for line in body.split("\n") if line.strip().startswith("```"))


def assert_fences_closed(body: str) -> None:
    """コードフェンス（```）が奇数個なら ValueError。段落番号と文分割の安定性を守るため。"""
    if count_fences(body) % 2 == 1:
        raise ValueError("コードフェンスが閉じていません")


def iter_content_lines(body: str) -> Iterator[tuple[int, str]]:
    """フェンス内・空行・見出し・表の行・罫線を除いた「地の文」行を (0始まりの行index, 生の行) で返す。"""
    in_code = False
    for i, raw in enumerate(body.split("\n")):
        stripped = raw.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not stripped:
            continue
        if is_heading(raw) or is_table_row(raw) or is_rule(raw):
            continue
        yield i, raw
