from __future__ import annotations

import re

from vault_lint.models import Citation

WIKILINK_RE = re.compile(r"\[\[([^\]\|#]+)(?:#[^\]\|]*)?(?:\|[^\]]*)?\]\]")
CITATION_RE = re.compile(r"\[\[(10_sources/[^\]\|#]+)#p(\d+)(?:\|[^\]]*)?\]\]")


def extract_wikilinks(text: str) -> list[str]:
    return [m.group(1).strip() for m in WIKILINK_RE.finditer(text)]


def _normalize_source(rel: str) -> str:
    rel = rel.strip()
    return rel if rel.endswith(".md") else rel + ".md"


def parse_citations(text: str) -> list[Citation]:
    return [
        Citation(source_rel=_normalize_source(m.group(1)), paragraph=int(m.group(2)), raw=m.group(0))
        for m in CITATION_RE.finditer(text)
    ]


def strip_citations(text: str) -> str:
    return CITATION_RE.sub("", text).strip()
