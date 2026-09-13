from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Note:
    """vault内の1ファイル。relはvaultルートからの相対パス（区切りは/）。"""
    path: Path
    rel: str
    frontmatter: dict
    body: str
    body_offset: int  # 本文1行目が元ファイルの何行目か（1始まり）


@dataclass(frozen=True)
class Citation:
    """出典印 [[10_sources/xxx#p3]] の解析結果。source_relは .md 付きに正規化する。"""
    source_rel: str
    paragraph: int
    raw: str


@dataclass(frozen=True)
class Sentence:
    text: str  # 出典印を取り除いた文
    line_no: int  # 元ファイルの行番号（1始まり）
    citations: tuple[Citation, ...]


@dataclass(frozen=True)
class Paragraph:
    index: int  # 1始まり
    text: str


@dataclass(frozen=True)
class LintFinding:
    kind: str  # uncited | broken_citation | cited | supported | unsupported | verify_error |
    # orphan | broken_link | ambiguous_link | duplicate | parse_error
    note_rel: str
    line_no: int
    text: str
    detail: str = ""
    score: float | None = None
    citations: tuple[Citation, ...] = ()


@dataclass(frozen=True)
class LintResult:
    date: str  # YYYY-MM-DD
    findings: tuple[LintFinding, ...]
    counts: dict[str, int] = field(default_factory=dict)
