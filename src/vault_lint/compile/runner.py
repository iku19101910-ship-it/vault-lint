from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from vault_lint.compile.parse import parse_response
from vault_lint.compile.prompt import RESPONSE_SCHEMA, build_prompt
from vault_lint.compile.proposals import new_proposal_id, write_proposal
from vault_lint.compile.render import render_append_fragment, render_new_page
from vault_lint.compile.state import changed_sources, file_hash, load_state
from vault_lint.compile.types import PageDraft, Proposal
from vault_lint.llm.provider import Provider
from vault_lint.vault.repo import Vault

INBOX_DIR = "00_inbox"
MAX_ATTEMPTS = 2


@dataclass(frozen=True)
class CompileReport:
    created: tuple[str, ...]
    skipped: tuple[tuple[str, str], ...]
    inbox_count: int


def _existing_pages(vault: Vault) -> list[tuple[str, str, tuple[str, ...]]]:
    out = []
    for rel in vault.iter_rels():
        try:
            note = vault.read_note(rel)
        except (ValueError, OSError):
            continue
        aliases = note.frontmatter.get("aliases") or []
        if isinstance(aliases, str):
            aliases = [aliases]
        out.append((rel, Path(rel).stem, tuple(str(a) for a in aliases)))
    return out


def _generate_drafts(vault: Vault, provider: Provider, source_rel: str) -> list[PageDraft]:
    paragraphs = vault.source_paragraphs(source_rel)
    if not paragraphs:
        raise ValueError("資料に本文がありません")
    prompt = build_prompt(source_rel, paragraphs, _existing_pages(vault))
    last_error: Exception | None = None
    for _ in range(MAX_ATTEMPTS):
        try:
            data = provider.generate(prompt, RESPONSE_SCHEMA)
            return parse_response(data, source_rel, len(paragraphs), vault)
        except (ValueError, RuntimeError) as e:
            last_error = e
    raise ValueError(f"{MAX_ATTEMPTS}回試行しても有効な応答が得られませんでした: {last_error}")


def _render_all(drafts: list[PageDraft], source_rel: str, date: str) -> dict[str, str]:
    return {
        d.target_rel: (render_append_fragment(d, source_rel, date) if d.is_append else render_new_page(d, source_rel, date))
        for d in drafts
    }


def run_compile(
    vault_root: Path,
    provider: Provider,
    proposals_dir: Path,
    state_path: Path,
    only: str | None = None,
    force: bool = False,
    now: datetime | None = None,
) -> CompileReport:
    """変更・新規の資料から提案を生成する。

    `only` を指定すると、その資料だけを対象にし（state を無視する）、`force`
    の指定は無視される — つまり `only` は `force` に優先する。
    """
    vault = Vault(vault_root)
    now = now or datetime.now()
    date = now.date().isoformat()
    state = {"sources": {}} if force else load_state(state_path)
    targets = changed_sources(vault, state)
    if only is not None:
        if not only.startswith("10_sources/") or ".." in Path(only).parts:
            raise ValueError(f"--only は 10_sources/ 配下のみ指定できます: {only}")
        if not vault.exists(only):
            raise FileNotFoundError(f"資料が見つかりません: {only}")
        targets = [(only, file_hash(vault.root / only))]
    created: list[str] = []
    skipped: list[tuple[str, str]] = []
    for source_rel, source_hash in targets:
        try:
            drafts = _generate_drafts(vault, provider, source_rel)
            base_hashes = {d.target_rel: file_hash(vault.root / d.target_rel) for d in drafts if d.is_append}
        except (ValueError, OSError) as e:
            skipped.append((source_rel, str(e)))
            continue
        proposal = Proposal(
            id=new_proposal_id(source_rel, now), source_rel=source_rel, source_hash=source_hash,
            created=date, pages=tuple(drafts), base_hashes=base_hashes,
        )
        try:
            write_proposal(proposals_dir, proposal, _render_all(drafts, source_rel, date))
        except FileExistsError:
            skipped.append((source_rel, f"提案IDが衝突しました: {proposal.id}（1秒待って再実行してください）"))
            continue
        created.append(proposal.id)
    inbox = [r for r in vault.iter_rels(folders=(INBOX_DIR,)) if Path(r).name != "README.md"]
    return CompileReport(created=tuple(created), skipped=tuple(skipped), inbox_count=len(inbox))
