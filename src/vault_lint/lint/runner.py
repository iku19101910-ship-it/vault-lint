from __future__ import annotations

from dataclasses import asdict
from datetime import date as _date
from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.lint.report import build_result, write_reports
from vault_lint.lint.structure import check_structure
from vault_lint.lint.verify import DEFAULT_THRESHOLD, VerifyStats, verify_findings
from vault_lint.llm.embed_cache import EmbedCache
from vault_lint.llm.provider import Provider
from vault_lint.llm.verdict_cache import VerdictCache
from vault_lint.models import LintFinding, LintResult
from vault_lint.vault.repo import Vault


def run_lint(
    vault_root: Path, reports_dir: Path, date: str | None = None,
    verify: str = "none", threshold: float = DEFAULT_THRESHOLD,
    provider: Provider | None = None, embed_cache_path: Path | None = None,
) -> LintResult:
    vault = Vault(vault_root)
    reports_dir = Path(reports_dir)
    findings: list[LintFinding] = []
    for rel in vault.iter_rels():
        try:
            note = vault.read_note(rel)
            findings.extend(classify_citations(vault, note))
        except (ValueError, OSError) as e:
            findings.append(LintFinding(kind="parse_error", note_rel=rel, line_no=0, text="", detail=str(e)))
    stats = VerifyStats()
    if verify != "none":
        if provider is None:
            raise ValueError("照合には provider が必要です")
        cache = None
        if verify in ("embedding", "both"):
            cache = EmbedCache(embed_cache_path or reports_dir / "embed_cache.sqlite", provider)
        verdicts = None
        if verify in ("llm", "both"):
            verdicts = VerdictCache(reports_dir / "verdict_cache.sqlite")
        try:
            findings, stats = verify_findings(vault, findings, verify, threshold, cache, provider, verdicts=verdicts)
        finally:
            if cache is not None:
                cache.close()
            if verdicts is not None:
                verdicts.close()
    findings.extend(check_structure(vault))
    result = build_result(findings, date or _date.today().isoformat())
    extra = {"verify": {"method": verify, "threshold": threshold, **asdict(stats)}}
    write_reports(result, vault, reports_dir, extra=extra)
    return result
