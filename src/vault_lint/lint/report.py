from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from vault_lint.models import LintFinding, LintResult
from vault_lint.vault.repo import Vault

_ORDER = ("uncited", "unsupported", "broken_citation", "broken_link", "ambiguous_link", "verify_error",
          "orphan", "duplicate", "parse_error", "supported", "cited")
_LABEL = {
    "uncited": "出典印のない文",
    "unsupported": "裏付けのない文",
    "broken_citation": "切れた出典",
    "broken_link": "切れたリンク",
    "ambiguous_link": "曖昧なリンク",
    "verify_error": "照合できなかった文",
    "orphan": "孤立ページ",
    "duplicate": "重複候補",
    "parse_error": "読めなかったノート",
}


def build_result(findings: list[LintFinding], date: str) -> LintResult:
    counts = dict(Counter(f.kind for f in findings))
    return LintResult(date=date, findings=tuple(findings), counts=counts)


def render_markdown(result: LintResult) -> str:
    lines = [f"# Lint Report {result.date}", "", "## 件数", ""]
    for kind in _ORDER:
        lines.append(f"- {kind}: {result.counts.get(kind, 0)}")
    for kind in _ORDER:
        if kind in ("cited", "supported"):
            continue
        items = [f for f in result.findings if f.kind == kind]
        if not items:
            continue
        lines += ["", f"## {_LABEL[kind]}（{len(items)}）", ""]
        for f in items:
            where = f"{f.note_rel}:{f.line_no}" if f.line_no else f.note_rel
            detail = f"　{f.detail}" if f.detail else ""
            lines.append(f"- `{where}` {f.text}{detail}")
    return "\n".join(lines) + "\n"


def write_reports(result: LintResult, vault: Vault, reports_dir: Path, extra: dict | None = None) -> tuple[Path, Path]:
    md_rel = "90_system/lint_report.md"
    vault.write_note(md_rel, render_markdown(result))
    md_path = vault.root / md_rel

    json_path = Path(reports_dir) / f"lint_{result.date}.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": 1,
        "vault": str(vault.root),
        "date": result.date,
        "counts": result.counts,
        "findings": [asdict(f) for f in result.findings],
        **(extra or {}),
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return md_path, json_path
