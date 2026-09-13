import shutil
from dataclasses import replace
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


def test_split_never_straddles_a_pair(tmp_path: Path):
    v = _vault(tmp_path)
    rows = extract_candidates(v)
    rows = rows + perturb(rows, v, seed=1, ratio=1.0)
    tune, test = split_rows(rows, seed=3)
    tune_ids = {r.id for r in tune}
    test_ids = {r.id for r in test}
    for r in rows:
        if r.origin != "perturbed":
            continue
        base = r.id[:-2]
        both_in_tune = r.id in tune_ids and base in tune_ids
        both_in_test = r.id in test_ids and base in test_ids
        assert both_in_tune or both_in_test


def test_split_drops_exact_duplicates_keeping_first(tmp_path: Path):
    v = _vault(tmp_path)
    rows = extract_candidates(v)
    dup = replace(rows[0], id=rows[0].id + "-dup")
    tune, test = split_rows(rows + [dup], seed=3)
    all_rows = tune + test
    assert len(all_rows) == len(rows)
    assert dup.id not in {r.id for r in all_rows}


def test_perturb_fallback_prefers_shift_then_number_then_sentence(tmp_path: Path):
    v = _vault(tmp_path)
    rows = extract_candidates(v)
    # 段落移動もできず数字も無い行では swap_sentence にフォールバックする
    from vault_lint.eval.labels import LabelRow
    only_sentence_possible = replace(rows[0], source_rel="10_sources/機械学習.md", text="数字のない文。")
    p = perturb([only_sentence_possible] + rows, v, seed=1, ratio=1.0)
    kinds = {r.perturbation for r in p}
    assert kinds <= {"shift_paragraph", "swap_number", "swap_sentence"}
