from __future__ import annotations

import hashlib
import json
import random
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.vault.repo import Vault

PERTURBATIONS = ("shift_paragraph", "swap_number", "swap_sentence")
_NUMBER = re.compile(r"\d+")


@dataclass(frozen=True)
class LabelRow:
    id: str
    text: str
    source_rel: str
    paragraph: int
    label: str
    origin: str
    perturbation: str | None
    human_checked: bool


def read_labels(path: Path) -> list[LabelRow]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(LabelRow(**json.loads(line)))
    return rows


def write_labels(path: Path, rows: list[LabelRow]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def extract_candidates(vault: Vault) -> list[LabelRow]:
    rows: list[LabelRow] = []
    for rel in vault.iter_rels():
        try:
            note = vault.read_note(rel)
        except (ValueError, OSError):
            continue
        for f in classify_citations(vault, note):
            if f.kind != "cited" or not f.citations:
                continue
            c = f.citations[0]
            rid = hashlib.sha256(f"{rel}:{f.line_no}:{f.text}".encode("utf-8")).hexdigest()[:12]
            rows.append(LabelRow(rid, f.text, c.source_rel, c.paragraph, "supported", "original", None, False))
    return rows


def _shift_paragraph(row: LabelRow, vault: Vault, rng: random.Random) -> LabelRow | None:
    n = len(vault.source_paragraphs(row.source_rel))
    if n < 2:
        return None
    choices = [i for i in range(1, n + 1) if i != row.paragraph]
    return replace(row, paragraph=rng.choice(choices))


def _swap_number(row: LabelRow, vault: Vault, rng: random.Random) -> LabelRow | None:
    m = _NUMBER.search(row.text)
    if not m:
        return None
    new = str(int(m.group(0)) + 1)
    return replace(row, text=row.text[:m.start()] + new + row.text[m.end():])


def _swap_sentence(row: LabelRow, others: list[LabelRow], rng: random.Random) -> LabelRow | None:
    pool = [o for o in others if o.source_rel != row.source_rel]
    if not pool:
        return None
    return replace(row, text=rng.choice(pool).text)


def perturb(rows: list[LabelRow], vault: Vault, seed: int, ratio: float = 1.0) -> list[LabelRow]:
    rng = random.Random(seed)
    originals = [r for r in rows if r.origin == "original"]
    chosen = rng.sample(originals, k=min(len(originals), round(len(originals) * ratio)))
    out: list[LabelRow] = []
    for i, row in enumerate(chosen):
        primary = PERTURBATIONS[i % 3]
        order = (primary, *[k for k in PERTURBATIONS if k != primary])
        result = None
        used = None
        for kind in order:
            if kind == "shift_paragraph":
                result = _shift_paragraph(row, vault, rng)
            elif kind == "swap_number":
                result = _swap_number(row, vault, rng)
            else:
                result = _swap_sentence(row, originals, rng)
            if result is not None:
                used = kind
                break
        if result is None:
            continue
        out.append(replace(result, id=row.id + "-p", label="unsupported", origin="perturbed", perturbation=used, human_checked=False))
    return out


def _dedupe(rows: list[LabelRow]) -> list[LabelRow]:
    seen: set[tuple[str, str, int]] = set()
    out: list[LabelRow] = []
    for r in rows:
        key = (r.text, r.source_rel, r.paragraph)
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def _base_id(row: LabelRow) -> str:
    return row.id.removesuffix("-p")


def split_rows(rows: list[LabelRow], seed: int) -> tuple[list[LabelRow], list[LabelRow]]:
    rng = random.Random(seed)
    deduped = _dedupe(rows)
    groups: dict[str, list[LabelRow]] = {}
    for r in deduped:
        groups.setdefault(_base_id(r), []).append(r)

    def group_origin(members: list[LabelRow]) -> str:
        return "perturbed" if any(r.origin == "perturbed" for r in members) else "original"

    tune: list[LabelRow] = []
    test: list[LabelRow] = []
    for origin in ("original", "perturbed"):
        group_ids = sorted((gid for gid, members in groups.items() if group_origin(members) == origin))
        rng.shuffle(group_ids)
        half = len(group_ids) // 2
        for gid in group_ids[:half]:
            tune.extend(groups[gid])
        for gid in group_ids[half:]:
            test.extend(groups[gid])
    return tune, test
