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
_MASK_CHAR = ""  # private-use char used as same-length filler for masked spans

_SINGLE_INITIAL_RE = re.compile(r"^[A-Z]$")
_ABBREVIATIONS = {
    "e.g", "i.e", "Dr", "Mr", "Mrs", "Ms", "Prof", "vs", "No", "cf", "Fig", "Eq",
}


def _is_abbreviation_period(masked_line: str, pos: int) -> bool:
    """True when the ASCII '.' at masked_line[pos] should not terminate a sentence.

    Covers Latin-name initials (single uppercase letter), a fixed list of common
    abbreviations (including the two-word "et al"), and a heuristic: a period
    followed by whitespace and then a lowercase letter is treated as
    mid-sentence (e.g. inside "e.g. gradient").
    """
    before = masked_line[:pos]
    tokens = before.split()
    if tokens:
        last = tokens[-1]
        if _SINGLE_INITIAL_RE.match(last) or last in _ABBREVIATIONS:
            return True
        if last == "al" and len(tokens) >= 2 and tokens[-2] == "et":
            return True
    tail = masked_line[pos + 1 :]
    m = re.match(r"\s+([A-Za-z])", tail)
    if m and m.group(1).islower():
        return True
    return False


_QUOTE_PAIRS = (
    ("「", "」"),
    ("『", "』"),
    ("（", "）"),
    ("(", ")"),
    ('"', '"'),
    ("［", "］"),
)


def _mask_wikilinks(line: str) -> str:
    """Replace [[...]] spans with same-length filler so terminators inside them are ignored."""
    return _WIKILINK_SPAN.sub(lambda m: _MASK_CHAR * len(m.group(0)), line)


def _mask_quotes(line: str) -> str:
    """Replace balanced quote/bracket spans with same-length filler.

    Non-nested, left-to-right matching of the pairs in _QUOTE_PAIRS. An
    unmatched opener masks nothing.
    """
    chars = list(line)
    n = len(chars)
    i = 0
    while i < n:
        ch = chars[i]
        pair = next((p for p in _QUOTE_PAIRS if p[0] == ch), None)
        if pair is None:
            i += 1
            continue
        opener, closer = pair
        j = line.find(closer, i + len(opener))
        if j == -1:
            i += 1
            continue
        end = j + len(closer)
        for k in range(i, end):
            chars[k] = _MASK_CHAR
        i = end
    return "".join(chars)


def _split_line(line: str) -> list[str]:
    masked = _mask_quotes(_mask_wikilinks(line))
    out: list[str] = []
    pos = 0
    search_from = 0
    while pos < len(line):
        m = _TERMINATOR.search(masked, search_from)
        if not m:
            rest = line[pos:].strip()
            if rest:
                out.append(rest)
            break
        if m.group(0) == "." and _is_abbreviation_period(masked, m.start()):
            search_from = m.end()
            continue
        end = m.end()
        while (c := _TRAILING_CITATION.match(line, end)):
            end = c.end()
        chunk = line[pos:end].strip()
        if chunk and not _NO_CONTENT.match(chunk):
            out.append(chunk)
        pos = end
        search_from = end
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
