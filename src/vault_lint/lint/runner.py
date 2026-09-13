from __future__ import annotations

from datetime import date as _date
from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.lint.report import build_result, write_reports
from vault_lint.lint.structure import check_structure
from vault_lint.models import LintFinding, LintResult
from vault_lint.vault.repo import Vault


def run_lint(vault_root: Path, reports_dir: Path, date: str | None = None) -> LintResult:
    vault = Vault(vault_root)
    findings: list[LintFinding] = []
    for rel in vault.iter_rels():
        try:
            note = vault.read_note(rel)
            findings.extend(classify_citations(vault, note))
        except (ValueError, OSError) as e:
            findings.append(LintFinding(kind="parse_error", note_rel=rel, line_no=0, text="", detail=str(e)))
    findings.extend(check_structure(vault))
    result = build_result(findings, date or _date.today().isoformat())
    write_reports(result, vault, Path(reports_dir))
    return result
