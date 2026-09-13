from __future__ import annotations

import re

from vault_lint.models import Sentence
from vault_lint.vault.links import CITATION_RE, parse_citations, strip_citations

_TERMINATOR = re.compile(r"[。．！？!?]|\.(?=\s|$)")
_TRAILING_CITATION = re.compile(r"\s*" + CITATION_RE.pattern)
_PREFIX = re.compile(r"^(?:[-*]\s+|\d+\.\s+|>\s+)+")


def _split_line(line: str) -> list[str]:
    out: list[str] = []
    pos = 0
    while pos < len(line):
        m = _TERMINATOR.search(line, pos)
        if not m:
            rest = line[pos:].strip()
            if rest:
                out.append(rest)
            break
        end = m.end()
        while (c := _TRAILING_CITATION.match(line, end)):
            end = c.end()
        chunk = line[pos:end].strip()
        if chunk:
            out.append(chunk)
        pos = end
    return out


def split_sentences(body: str, body_offset: int) -> list[Sentence]:
    result: list[Sentence] = []
    in_code = False
    for i, raw in enumerate(body.split("\n")):
        line_no = body_offset + i
        stripped = raw.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not stripped or stripped.startswith("#"):
            continue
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
