from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from vault_lint.compile.parse import sanitize_filename
from vault_lint.compile.types import CitedSentence, PageDraft, Proposal

MANIFEST = "manifest.json"


def new_proposal_id(source_rel: str, now: datetime) -> str:
    return f"{now.strftime('%Y%m%d-%H%M%S')}_{sanitize_filename(Path(source_rel).stem)}"


def _subdir(page: PageDraft) -> str:
    return "append" if page.is_append else "new"


def write_proposal(proposals_dir: Path, proposal: Proposal, rendered: dict[str, str]) -> Path:
    seen: set[str] = set()
    for page in proposal.pages:
        if page.target_rel in seen:
            raise ValueError(f"複数のページが同じファイルになります: {page.target_rel}")
        seen.add(page.target_rel)
    d = Path(proposals_dir) / proposal.id
    if d.exists():
        raise FileExistsError(f"提案が既に存在します: {proposal.id}")
    d.mkdir(parents=True)
    for page in proposal.pages:
        if page.target_rel not in rendered:
            raise ValueError(f"描画結果がありません: {page.target_rel}")
        out = d / _subdir(page) / page.target_rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered[page.target_rel], encoding="utf-8")
    (d / MANIFEST).write_text(json.dumps(asdict(proposal), ensure_ascii=False, indent=2), encoding="utf-8")
    return d


def _from_dict(data: dict) -> Proposal:
    pages = tuple(
        PageDraft(
            kind=p["kind"], title=p["title"], aliases=tuple(p["aliases"]), summary_line=p["summary_line"],
            sentences=tuple(CitedSentence(s["text"], tuple(s["paragraphs"])) for s in p["sentences"]),
            target_rel=p["target_rel"], is_append=p["is_append"],
        )
        for p in data["pages"]
    )
    return Proposal(
        id=data["id"], source_rel=data["source_rel"], source_hash=data["source_hash"], created=data["created"],
        pages=pages, base_hashes=dict(data.get("base_hashes", {})), status=data.get("status", "pending"),
    )


def load_proposal(proposals_dir: Path, proposal_id: str) -> Proposal:
    path = Path(proposals_dir) / proposal_id / MANIFEST
    if not path.is_file():
        raise FileNotFoundError(f"提案が見つかりません: {proposal_id}")
    return _from_dict(json.loads(path.read_text(encoding="utf-8")))


def list_proposals(proposals_dir: Path, status: str | None = "pending") -> list[Proposal]:
    root = Path(proposals_dir)
    if not root.is_dir():
        return []
    out = []
    for d in sorted(p for p in root.iterdir() if (p / MANIFEST).is_file()):
        prop = load_proposal(root, d.name)
        if status is None or prop.status == status:
            out.append(prop)
    return out


def load_rendered(proposals_dir: Path, proposal: Proposal) -> dict[str, str]:
    d = Path(proposals_dir) / proposal.id
    return {
        page.target_rel: (d / _subdir(page) / page.target_rel).read_text(encoding="utf-8")
        for page in proposal.pages
    }


def set_status(proposals_dir: Path, proposal_id: str, status: str) -> None:
    prop = load_proposal(proposals_dir, proposal_id)
    data = asdict(prop)
    data["status"] = status
    (Path(proposals_dir) / proposal_id / MANIFEST).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
