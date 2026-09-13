from __future__ import annotations

from datetime import date as _date
from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.lint.report import build_result, write_reports
from vault_lint.lint.structure import check_structure
from vault_lint.models import LintResult
from vault_lint.vault.repo import Vault


def run_lint(vault_root: Path, reports_dir: Path, date: str | None = None) -> LintResult:
    vault = Vault(vault_root)
    findings = []
    for note in vault.iter_notes():
        findings.extend(classify_citations(vault, note))
    findings.extend(check_structure(vault))
    result = build_result(findings, date or _date.today().isoformat())
    write_reports(result, vault.root, Path(reports_dir))
    return result
