from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from vault_lint.compile.proposals import load_rendered
from vault_lint.compile.types import Proposal
from vault_lint.vault.repo import Vault


@dataclass
class LoadResult:
    reports: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _load_glob(reports_dir: Path, pattern: str) -> LoadResult:
    res = LoadResult()
    root = Path(reports_dir)
    if not root.is_dir():
        return res
    for path in sorted(root.glob(pattern)):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "date" not in data:
                raise ValueError("date がありません")
            res.reports.append(data)
        except (ValueError, OSError) as e:
            res.errors.append(f"{path.name}: {e}")
    res.reports.sort(key=lambda r: r["date"])
    return res


def load_lint_reports(reports_dir: Path) -> LoadResult:
    return _load_glob(reports_dir, "lint_*.json")


def load_eval_reports(reports_dir: Path) -> LoadResult:
    return _load_glob(reports_dir, "eval_*.json")


def trend_table(reports: list[dict], kinds: tuple[str, ...]) -> list[dict]:
    return [{"date": r["date"], **{k: int(r.get("counts", {}).get(k, 0)) for k in kinds}} for r in reports]


def latest(reports: list[dict]) -> dict | None:
    return reports[-1] if reports else None


def filter_findings(report: dict, kinds: set[str] | None, note_contains: str) -> list[dict]:
    rows = [
        f for f in report.get("findings", [])
        if (kinds is None or f.get("kind") in kinds) and (note_contains in f.get("note_rel", ""))
    ]
    return sorted(rows, key=lambda f: (f.get("note_rel", ""), int(f.get("line_no", 0))))


def paragraph_text(vault: Vault, source_rel: str, paragraph: int) -> str:
    try:
        paragraphs = vault.source_paragraphs(source_rel)
        return paragraphs[paragraph - 1].text
    except (FileNotFoundError, ValueError, IndexError) as e:
        return f"（段落を読めません: {e or '段落番号が範囲外'}）"


def proposal_view(proposals_dir: Path, proposal: Proposal) -> list[dict]:
    rendered = load_rendered(proposals_dir, proposal)
    return [
        {"target_rel": p.target_rel, "kind": p.kind, "is_append": p.is_append, "content": rendered[p.target_rel]}
        for p in proposal.pages
    ]
