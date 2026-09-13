import shutil
from pathlib import Path

from vault_lint.eval.labels import LabelRow, extract_candidates, perturb, read_labels, split_rows, write_labels
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _vault(tmp_path: Path) -> Vault:
    dst = tmp_path / "v"
    shutil.copytree(FIXTURE, dst)
    (dst / "10_sources" / "統計.md").write_text("---\ntype: source\n---\n# 統計\n\n平均は2000年に定義された。\n\n分散もある。\n", encoding="utf-8")
    (dst / "20_summaries" / "統計の要約.md").write_text("---\ntype: summary\n---\n# 統計の要約\n\n平均は2000年に定義された。[[10_sources/統計#p1]]\n", encoding="utf-8")
    return Vault(dst)


def test_extract_candidates_only_cited_with_single_citation(tmp_path: Path):
    rows = extract_candidates(_vault(tmp_path))
    assert all(r.origin == "original" and r.label == "supported" and not r.human_checked for r in rows)
    texts = {r.text for r in rows}
    assert "平均は2000年に定義された。" in texts and "深層学習は2010年代に普及した。" not in texts
    assert len({r.id for r in rows}) == len(rows)


def test_perturb_creates_unsupported_rows_with_three_kinds(tmp_path: Path):
    v = _vault(tmp_path)
    rows = extract_candidates(v)
    p = perturb(rows, v, seed=1, ratio=1.0)
    assert p and all(r.label == "unsupported" and r.origin == "perturbed" for r in p)
    kinds = {r.perturbation for r in p}
    assert kinds <= {"shift_paragraph", "swap_number", "swap_sentence"}
    assert all(r.id.endswith("-p") for r in p)
    num = [r for r in p if r.perturbation == "swap_number"]
    if num:
        assert "2001" in num[0].text


def test_roundtrip_and_split(tmp_path: Path):
    v = _vault(tmp_path)
    rows = extract_candidates(v)
    rows = rows + perturb(rows, v, seed=1)
    path = tmp_path / "labels.jsonl"
    write_labels(path, rows)
    back = read_labels(path)
    assert back == rows
    tune, test = split_rows(rows, seed=3)
    assert len(tune) + len(test) == len(rows)
    assert {r.id for r in tune}.isdisjoint({r.id for r in test})
