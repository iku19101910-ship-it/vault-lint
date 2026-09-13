from __future__ import annotations

import re

from vault_lint.models import Sentence
from vault_lint.vault.lines import iter_content_lines
from vault_lint.vault.links import CITATION_RE, parse_citations, strip_citations

_TERMINATOR = re.compile(r"[。．！？!?]|\.(?=\s|$)")
_TRAILING_CITATION = re.compile(r"\s*" + CITATION_RE.pattern)
_PREFIX = re.compile(r"^(?:[-*]\s+|\d+\.\s+|>\s+)+")
_WIKILINK_SPAN = re.compile(r"\[\[[^\]]*\]\]")
_NO_CONTENT = re.compile(r"^[\d.\s]*$")
_MASK_CHAR = "\ue000"  # 私用領域の文字。[[...]] の内容を同じ長さで覆い隠す


def _mask_wikilinks(line: str) -> str:
    """[[...]] の中身を同じ長さのプレースホルダ文字に置き換え、内部の句読点で分割されないようにする。"""
    return _WIKILINK_SPAN.sub(lambda m: _MASK_CHAR * len(m.group(0)), line)


def _split_line(line: str) -> list[str]:
    masked = _mask_wikilinks(line)
    out: list[str] = []
    pos = 0
    while pos < len(line):
        m = _TERMINATOR.search(masked, pos)
        if not m:
            rest = line[pos:].strip()
            if rest:
                out.append(rest)
            break
        end = m.end()
        while (c := _TRAILING_CITATION.match(line, end)):
            end = c.end()
        chunk = line[pos:end].strip()
        if chunk and not _NO_CONTENT.match(chunk):
            out.append(chunk)
        pos = end
    return out


def split_sentences(body: str, body_offset: int) -> list[Sentence]:
    result: list[Sentence] = []
    for i, raw in iter_content_lines(body):
        line_no = body_offset + i
        stripped = raw.strip()
        text = _PREFIX.sub("", stripped)
        for chunk in _split_line(text):
            result.append(
                Sentence(
                    text=strip_citations(chunk),
                    line_no=line_no,
                    citations=tuple(parse_citations(chunk)),
                )
            )
    return result
