from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path

from vault_lint.compile.apply import _merged_append_text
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
    if paragraph < 1:
        return f"（段落を読めません: 段落番号が範囲外です: {paragraph}）"
    try:
        paragraphs = vault.source_paragraphs(source_rel)
        return paragraphs[paragraph - 1].text
    except (FileNotFoundError, ValueError, IndexError) as e:
        return f"（段落を読めません: {e}）"


def proposal_view(proposals_dir: Path, proposal: Proposal) -> list[dict]:
    rendered = load_rendered(proposals_dir, proposal)
    return [
        {"target_rel": p.target_rel, "kind": p.kind, "is_append": p.is_append, "content": rendered[p.target_rel]}
        for p in proposal.pages
    ]


def proposal_diff(vault_root: Path, proposals_dir: Path, proposal: Proposal) -> list[dict]:
    rendered = load_rendered(proposals_dir, proposal)
    root = Path(vault_root)
    today = _date.today().isoformat()
    out = []
    for page in proposal.pages:
        target = root / page.target_rel
        current = target.read_text(encoding="utf-8-sig") if target.is_file() else ""
        fragment = rendered[page.target_rel]
        if page.is_append:
            new_text = _merged_append_text(current, page, proposal.source_rel, today, fragment)
        else:
            new_text = fragment
        diff = "".join(difflib.unified_diff(
            current.splitlines(keepends=True), new_text.splitlines(keepends=True),
            fromfile=f"{page.target_rel} (現在)", tofile=f"{page.target_rel} (承認後)",
        ))
        out.append({
            "target_rel": page.target_rel, "kind": page.kind, "is_append": page.is_append,
            "content": new_text, "diff": diff,
        })
    return out
