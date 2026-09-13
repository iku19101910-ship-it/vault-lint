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
        order = PERTURBATIONS[i % 3:] + PERTURBATIONS[: i % 3]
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


def split_rows(rows: list[LabelRow], seed: int) -> tuple[list[LabelRow], list[LabelRow]]:
    rng = random.Random(seed)
    tune: list[LabelRow] = []
    test: list[LabelRow] = []
    for origin in ("original", "perturbed"):
        group = sorted((r for r in rows if r.origin == origin), key=lambda r: r.id)
        rng.shuffle(group)
        half = len(group) // 2
        tune.extend(group[:half])
        test.extend(group[half:])
    return tune, test
