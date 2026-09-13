from __future__ import annotations

from vault_lint.models import LintFinding, Note
from vault_lint.vault.repo import Vault
from vault_lint.vault.sentences import split_sentences


def _check_citation(vault: Vault, source_rel: str, paragraph: int) -> str | None:
    """問題なければ None、問題があれば理由を返す。"""
    try:
        paragraphs = vault.source_paragraphs(source_rel)
    except FileNotFoundError:
        return f"資料が存在しません: {source_rel}"
    except ValueError as e:
        return f"資料を解析できません: {source_rel}（{e}）"
    if not 1 <= paragraph <= len(paragraphs):
        return f"段落 p{paragraph} は存在しません（{source_rel} は {len(paragraphs)} 段落）"
    return None


def classify_citations(vault: Vault, note: Note) -> list[LintFinding]:
    findings: list[LintFinding] = []
    for s in split_sentences(note.body, note.body_offset):
        if not s.citations:
            findings.append(LintFinding("uncited", note.rel, s.line_no, s.text))
            continue
        problems = [
            reason
            for c in s.citations
            if (reason := _check_citation(vault, c.source_rel, c.paragraph)) is not None
        ]
        if problems:
            findings.append(
                LintFinding(
                    "broken_citation", note.rel, s.line_no, s.text, "; ".join(problems), citations=s.citations
                )
            )
        else:
            targets = ", ".join(f"{c.source_rel}#p{c.paragraph}" for c in s.citations)
            findings.append(LintFinding("cited", note.rel, s.line_no, s.text, targets, citations=s.citations))
    return findings
