from __future__ import annotations

import json
import re
from datetime import date as _date
from datetime import datetime
from pathlib import Path

from vault_lint.compile.proposals import load_proposal, load_rendered, set_status
from vault_lint.compile.state import file_hash, load_state, save_state
from vault_lint.compile.types import KIND_FOLDER, PageDraft, Proposal
from vault_lint.vault.frontmatter import merge_frontmatter, render_frontmatter, split_frontmatter
from vault_lint.vault.repo import Vault

INDEX_REL = "90_system/index.md"
LOG_REL = "90_system/log.md"
_SECTION = {"summary": "## Sources", "entity": "## Entities", "concept": "## Concepts"}
_PLACEHOLDER = "まだありません。"
_FOLDER_KIND = {v: k for k, v in KIND_FOLDER.items()}


def _link(rel: str) -> str:
    return rel[:-3] if rel.endswith(".md") else rel


def _source_link(source_rel: str) -> str:
    return f"[[{_link(source_rel)}]]"


def update_index(text: str, kind: str, rel: str, summary_line: str) -> str:
    heading = _SECTION[kind]
    link_rel = _link(rel)
    suffix = f" — {summary_line}" if summary_line else ""
    line = f"- [[{link_rel}]]{suffix}"
    if re.search(rf"\[\[{re.escape(link_rel)}(\|[^\]]*)?\]\]", text):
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
    if not section:
        section = ["", line]
    else:
        section.append(line)
    new_lines = lines[:start + 1] + section + ([""] if end < len(lines) else [""]) + lines[end:]
    return "\n".join(new_lines)


def _merged_append_text(current: str, page: PageDraft, source_rel: str, date: str, fragment: str) -> str:
    """追記対象ページの既存 frontmatter に別名・出典・updated を統合し、本文末尾に fragment を足す。

    frontmatter が無いページには、種別（フォルダから逆引き）・status: draft・created: date の
    最小限の frontmatter を新設する。
    """
    fm, body, _ = split_frontmatter(current)
    if not fm:
        folder = page.target_rel.split("/", 1)[0]
        fm = {"type": _FOLDER_KIND.get(folder, page.kind), "status": "draft", "created": date}
    merged = merge_frontmatter(fm, aliases=page.aliases, source_link=_source_link(source_rel), updated=date)
    return render_frontmatter(merged) + body.rstrip("\n") + "\n" + fragment


def append_log(text: str, date: str, proposal_id: str, written: list[str]) -> str:
    items = "\n".join(f"- {rel}" for rel in written)
    return text.rstrip("\n") + f"\n\n## {date} | compile approve {proposal_id}\n\n{items}\n"


def _record_decision(
    decisions_path: Path, proposal: Proposal, decision: str, reason: str, date: str, now: datetime | None = None
) -> None:
    decisions_path = Path(decisions_path)
    decisions_path.parent.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now()
    row = {
        "proposal_id": proposal.id,
        "source_rel": proposal.source_rel,
        "decision": decision,
        "reason": reason,
        "date": date,
        "timestamp": now.isoformat(timespec="seconds"),
        "pages": [
            {"rel": p.target_rel, "kind": p.kind, "is_append": p.is_append, "sentences": len(p.sentences)}
            for p in proposal.pages
        ],
    }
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


def _write_all(vault: Vault, proposal: Proposal, rendered: dict[str, str], date: str) -> list[str]:
    """proposal の各ページ・index.md・log.md を vault に書き込む（1つのトランザクションとして扱う）。

    途中で例外が起きた場合は、それまでに書き込んだファイル（ページ・index・log）を全て元に戻して
    から例外を再送出する（部分書き込みを残さない）。個々の復元が失敗しても他の復元は試み、失敗した
    ファイル名を添えて元の例外を再送出する。戻り値はページの target_rel のみ（index/logは含まない）。
    """
    page_written: list[str] = []
    all_written: list[str] = []
    originals: dict[str, str | None] = {}
    try:
        for page in proposal.pages:
            path = vault.root / page.target_rel
            if page.is_append:
                originals[page.target_rel] = path.read_text(encoding="utf-8-sig")
                new_text = _merged_append_text(
                    originals[page.target_rel], page, proposal.source_rel, date, rendered[page.target_rel]
                )
                vault.write_note(page.target_rel, new_text)
            else:
                originals[page.target_rel] = None
                vault.write_note(page.target_rel, rendered[page.target_rel])
            page_written.append(page.target_rel)
            all_written.append(page.target_rel)

        index_path = vault.root / INDEX_REL
        originals[INDEX_REL] = index_path.read_text(encoding="utf-8-sig") if index_path.is_file() else None
        index_text = originals[INDEX_REL] if originals[INDEX_REL] is not None else "# Index\n"
        for page in proposal.pages:
            index_text = update_index(index_text, page.kind, page.target_rel, page.summary_line)
        vault.write_note(INDEX_REL, index_text)
        all_written.append(INDEX_REL)

        log_path = vault.root / LOG_REL
        originals[LOG_REL] = log_path.read_text(encoding="utf-8-sig") if log_path.is_file() else None
        log_text = originals[LOG_REL] if originals[LOG_REL] is not None else "# Log\n"
        vault.write_note(LOG_REL, append_log(log_text, date, proposal.id, page_written))
        all_written.append(LOG_REL)
    except Exception as exc:
        failed_restores: list[str] = []
        for rel in reversed(all_written):
            try:
                original = originals[rel]
                if original is None:
                    (vault.root / rel).unlink(missing_ok=True)
                else:
                    vault.write_note(rel, original)
            except Exception:
                failed_restores.append(rel)
        vault.refresh()
        if failed_restores:
            note = f"（復元できなかったファイル: {', '.join(failed_restores)}）"
            raise type(exc)(f"{exc}{note}") from exc
        raise
    return page_written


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
    written = _write_all(vault, proposal, rendered, date)

    # vault への書き込みが全て完了した後、state.json → decisions.jsonl → set_status の順に記録する。
    # ここでの失敗は vault の書き込みをロールバックしない（既に確定済みのため）。どこまで完了したかを
    # 添えて例外を送出する。
    completed: list[str] = []
    try:
        state = load_state(state_path)
        state["sources"][proposal.source_rel] = proposal.source_hash
        save_state(state_path, state)
        completed.append("state.json")
        _record_decision(decisions_path, proposal, "approved", "", date)
        completed.append("decisions.jsonl")
        set_status(proposals_dir, proposal_id, "approved")
        completed.append("set_status")
    except Exception as e:
        done = "、".join(completed) if completed else "なし"
        raise RuntimeError(
            f"vault への書き込みは完了しましたが、承認記録の更新に失敗しました（完了: {done}）: {e}"
        ) from e
    return written


def reject(proposals_dir: Path, proposal_id: str, decisions_path: Path, reason: str, date: str | None = None) -> None:
    date = date or _date.today().isoformat()
    proposal = load_proposal(proposals_dir, proposal_id)
    if proposal.status != "pending":
        raise ValueError(f"提案 {proposal_id} は pending ではありません（{proposal.status}）")
    _record_decision(decisions_path, proposal, "rejected", reason, date)
    set_status(proposals_dir, proposal_id, "rejected")
