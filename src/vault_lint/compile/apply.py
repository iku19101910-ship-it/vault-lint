from __future__ import annotations

import json
from datetime import date as _date
from pathlib import Path

from vault_lint.compile.proposals import load_proposal, load_rendered, set_status
from vault_lint.compile.state import file_hash, load_state, save_state
from vault_lint.compile.types import Proposal
from vault_lint.vault.repo import Vault

INDEX_REL = "90_system/index.md"
LOG_REL = "90_system/log.md"
_SECTION = {"summary": "## Sources", "entity": "## Entities", "concept": "## Concepts"}
_PLACEHOLDER = "まだありません。"


def _link(rel: str) -> str:
    return rel[:-3] if rel.endswith(".md") else rel


def update_index(text: str, kind: str, rel: str, summary_line: str) -> str:
    heading = _SECTION[kind]
    line = f"- [[{_link(rel)}]] — {summary_line}".rstrip(" —")
    if f"[[{_link(rel)}]]" in text:
        return text
    lines = text.split("\n")
    try:
        start = lines.index(heading)
    except ValueError:
        return text.rstrip("\n") + f"\n\n{heading}\n\n{line}\n"
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    section = lines[start + 1:end]
    section = [l for l in section if l.strip() != _PLACEHOLDER]
    while section and section[-1].strip() == "":
        section.pop()
    if not section or section == [""]:
        section = ["", line]
    else:
        section.append(line)
    new_lines = lines[:start + 1] + section + ([""] if end < len(lines) else [""]) + lines[end:]
    return "\n".join(new_lines)


def append_log(text: str, date: str, proposal_id: str, written: list[str]) -> str:
    items = "\n".join(f"- {rel}" for rel in written)
    return text.rstrip("\n") + f"\n\n## {date} | compile approve {proposal_id}\n\n{items}\n"


def _record_decision(decisions_path: Path, proposal: Proposal, decision: str, reason: str, date: str) -> None:
    decisions_path = Path(decisions_path)
    decisions_path.parent.mkdir(parents=True, exist_ok=True)
    row = {"proposal_id": proposal.id, "source_rel": proposal.source_rel, "decision": decision,
           "reason": reason, "date": date, "pages": [p.target_rel for p in proposal.pages]}
    with decisions_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _check_unchanged(vault: Vault, proposal: Proposal) -> None:
    source_path = vault.root / proposal.source_rel
    if not source_path.is_file() or file_hash(source_path) != proposal.source_hash:
        raise ValueError(f"提案作成後に資料が変わりました: {proposal.source_rel}")
    for page in proposal.pages:
        path = vault.root / page.target_rel
        if page.is_append:
            if not path.is_file() or file_hash(path) != proposal.base_hashes.get(page.target_rel):
                raise ValueError(f"提案作成後にファイルが変わりました: {page.target_rel}")
        elif path.exists():
            raise ValueError(f"提案作成後にファイルが変わりました（新規予定のページが既に存在）: {page.target_rel}")


def _write_pages(vault: Vault, proposal: Proposal, rendered: dict[str, str]) -> list[str]:
    """proposal の各ページを vault に書き込む。途中で例外が起きた場合は、それまでに
    書き込んだページを全て元に戻してから例外を再送出する（部分書き込みを残さない）。"""
    written: list[str] = []
    originals: dict[str, str | None] = {}
    try:
        for page in proposal.pages:
            path = vault.root / page.target_rel
            if page.is_append:
                originals[page.target_rel] = path.read_text(encoding="utf-8-sig")
                current = originals[page.target_rel]
                vault.write_note(page.target_rel, current.rstrip("\n") + "\n" + rendered[page.target_rel])
            else:
                originals[page.target_rel] = None
                vault.write_note(page.target_rel, rendered[page.target_rel])
            written.append(page.target_rel)
    except Exception:
        for rel in written:
            original = originals[rel]
            if original is None:
                (vault.root / rel).unlink(missing_ok=True)
            else:
                vault.write_note(rel, original)
        vault.refresh()
        raise
    return written


def approve(
    vault_root: Path, proposals_dir: Path, proposal_id: str, state_path: Path, decisions_path: Path,
    date: str | None = None,
) -> list[str]:
    date = date or _date.today().isoformat()
    vault = Vault(vault_root)
    proposal = load_proposal(proposals_dir, proposal_id)
    if proposal.status != "pending":
        raise ValueError(f"提案 {proposal_id} は pending ではありません（{proposal.status}）")
    _check_unchanged(vault, proposal)
    rendered = load_rendered(proposals_dir, proposal)
    written = _write_pages(vault, proposal, rendered)
    index_path = vault.root / INDEX_REL
    index_text = index_path.read_text(encoding="utf-8-sig") if index_path.is_file() else "# Index\n"
    for page in proposal.pages:
        index_text = update_index(index_text, page.kind, page.target_rel, page.summary_line)
    vault.write_note(INDEX_REL, index_text)
    log_path = vault.root / LOG_REL
    log_text = log_path.read_text(encoding="utf-8-sig") if log_path.is_file() else "# Log\n"
    vault.write_note(LOG_REL, append_log(log_text, date, proposal_id, written))
    state = load_state(state_path)
    state["sources"][proposal.source_rel] = proposal.source_hash
    save_state(state_path, state)
    _record_decision(decisions_path, proposal, "approved", "", date)
    set_status(proposals_dir, proposal_id, "approved")
    return written


def reject(proposals_dir: Path, proposal_id: str, decisions_path: Path, reason: str, date: str | None = None) -> None:
    date = date or _date.today().isoformat()
    proposal = load_proposal(proposals_dir, proposal_id)
    if proposal.status != "pending":
        raise ValueError(f"提案 {proposal_id} は pending ではありません（{proposal.status}）")
    _record_decision(decisions_path, proposal, "rejected", reason, date)
    set_status(proposals_dir, proposal_id, "rejected")
