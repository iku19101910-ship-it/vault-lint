from __future__ import annotations

from itertools import combinations
from pathlib import Path

from vault_lint.models import LintFinding, Note
from vault_lint.vault.links import CITATION_RE, extract_wikilinks
from vault_lint.vault.repo import Vault


_DUPLICATE_STOPLIST = {"readme", "index", "moc"}


def _norm(s: str) -> str:
    return "".join(s.lower().split())


def _names(note: Note) -> set[str]:
    names = {_norm(Path(note.rel).stem)}
    aliases = note.frontmatter.get("aliases") or []
    if isinstance(aliases, str):
        aliases = [aliases]
    names.update(_norm(str(a)) for a in aliases)
    return {n for n in names if n and n not in _DUPLICATE_STOPLIST}


def _find_orphans(vault: Vault, all_notes: list[Note]) -> list[LintFinding]:
    inlinks: dict[str, int] = {}
    for note in all_notes:
        for target in extract_wikilinks(note.body):
            rel = vault.resolve_link(target)
            if rel and rel != note.rel:
                inlinks[rel] = inlinks.get(rel, 0) + 1
    lint_rels = set(vault.iter_rels())
    return [
        LintFinding("orphan", n.rel, 0, Path(n.rel).stem, "どのノートからもリンクされていません")
        for n in all_notes
        if n.rel in lint_rels and inlinks.get(n.rel, 0) == 0
    ]


def _find_broken_links(vault: Vault, notes: list[Note]) -> list[LintFinding]:
    findings = []
    for note in notes:
        in_code = False
        for i, line in enumerate(note.body.split("\n")):
            if line.strip().startswith("```"):
                in_code = not in_code
                continue
            if in_code:
                continue
            without_citations = CITATION_RE.sub("", line)
            for target in extract_wikilinks(without_citations):
                status, matches = vault.resolve_link_detail(target)
                if status == "missing":
                    findings.append(
                        LintFinding("broken_link", note.rel, note.body_offset + i, line.strip(), f"リンク先が見つかりません: {target}")
                    )
                elif status == "ambiguous":
                    findings.append(
                        LintFinding(
                            "ambiguous_link",
                            note.rel,
                            note.body_offset + i,
                            line.strip(),
                            f"候補が複数あります: {', '.join(matches)}",
                        )
                    )
    return findings


def _find_duplicates(notes: list[Note]) -> list[LintFinding]:
    findings = []
    for a, b in combinations(notes, 2):
        shared = _names(a) & _names(b)
        if shared:
            findings.append(
                LintFinding("duplicate", a.rel, 0, ", ".join(sorted(shared)), b.rel)
            )
    return findings


def _readable_notes(vault: Vault, folders: tuple[str, ...] | None) -> list[Note]:
    """読めないノートは runner 側で parse_error として報告済みなので、ここでは静かに除外する。"""
    notes = []
    for rel in vault.iter_rels(folders):
        try:
            notes.append(vault.read_note(rel))
        except (ValueError, OSError):
            continue
    return notes


def check_structure(vault: Vault) -> list[LintFinding]:
    all_notes = _readable_notes(vault, folders=None)
    lint_notes = _readable_notes(vault, folders=Vault.LINT_FOLDERS)
    return (
        _find_orphans(vault, all_notes)
        + _find_broken_links(vault, lint_notes)
        + _find_duplicates(lint_notes)
    )
