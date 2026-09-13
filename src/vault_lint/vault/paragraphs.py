from __future__ import annotations

from vault_lint.models import Paragraph
from vault_lint.vault.frontmatter import split_frontmatter


def _is_heading_only(block: list[str]) -> bool:
    return all(line.strip().startswith("#") for line in block)


def split_paragraphs(text: str) -> list[Paragraph]:
    _, body, _ = split_frontmatter(text)
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in body.split("\n"):
        if line.strip():
            current.append(line.rstrip())
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    result: list[Paragraph] = []
    for block in blocks:
        if _is_heading_only(block):
            continue
        result.append(Paragraph(index=len(result) + 1, text="\n".join(block)))
    return result
