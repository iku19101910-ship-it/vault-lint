from __future__ import annotations

from dataclasses import dataclass, field

PAGE_KINDS = ("summary", "entity", "concept")
KIND_FOLDER = {"summary": "20_summaries", "entity": "30_entities", "concept": "40_concepts"}


@dataclass(frozen=True)
class CitedSentence:
    text: str
    paragraphs: tuple[int, ...]


@dataclass(frozen=True)
class PageDraft:
    kind: str
    title: str
    aliases: tuple[str, ...]
    summary_line: str
    sentences: tuple[CitedSentence, ...]
    target_rel: str
    is_append: bool


@dataclass(frozen=True)
class Proposal:
    id: str
    source_rel: str
    source_hash: str
    created: str
    pages: tuple[PageDraft, ...]
    base_hashes: dict[str, str] = field(default_factory=dict)
    status: str = "pending"
