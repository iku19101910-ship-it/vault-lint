import json
import shutil
from pathlib import Path

import pytest

from vault_lint.eval.labels import LabelRow, extract_candidates, perturb, split_rows, write_labels
from vault_lint.eval.metrics import best_threshold
from vault_lint.eval.runner import run_eval
from vault_lint.llm.provider import FakeProvider
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


class OracleProvider(FakeProvider):
    """文と段落が同じなら yes、違えば no を返す LLM の代わり。埋め込みは文字列の一致度で。"""
    def generate(self, prompt, schema):
        self.calls.append(prompt)
        sent = prompt.split("## 文\n")[1].split("\n\n## 段落")[0].strip()
        para = prompt.split("## 段落\n")[1]
        return {"verdict": "yes" if sent in para else "no", "reason": "oracle"}

    def embed(self, texts):
        return [[1.0 if "平均" in t else 0.0, 1.0 if "2000" in t else 0.0, 1.0 if "分散" in t else 0.0, 0.1] for t in texts]


def _vault(tmp_path: Path) -> Path:
    dst = tmp_path / "v"
    shutil.copytree(FIXTURE, dst)
    (dst / "10_sources" / "統計.md").write_text("---\ntype: source\n---\n# 統計\n\n平均は2000年に定義された。\n\n分散もある。\n", encoding="utf-8")
    (dst / "20_summaries" / "統計の要約.md").write_text("---\ntype: summary\n---\n# 統計の要約\n\n平均は2000年に定義された。[[10_sources/統計#p1]]\n分散もある。[[10_sources/統計#p2]]\n", encoding="utf-8")
    return dst


def test_run_eval_writes_reports_for_all_methods(tmp_path: Path):
    vault = _vault(tmp_path)
    v = Vault(vault)
    rows = extract_candidates(v)
    rows = rows + perturb(rows, v, seed=1)
    labels = tmp_path / "labels.jsonl"
    write_labels(labels, rows)
    provider = OracleProvider()
    rep = run_eval(vault, labels, provider, ("embedding", "llm", "both"), seed=2,
                   embed_cache_path=tmp_path / "c.sqlite", out_dir=tmp_path / "out", date="2026-09-14")
    assert rep.n_tune + rep.n_test == len(rows) and rep.n_test > 0
    assert [r.method for r in rep.results] == ["embedding", "llm", "both"]
    llm = [r for r in rep.results if r.method == "llm"][0]
    assert llm.llm_calls == rep.n_test and llm.errors == 0
    both = [r for r in rep.results if r.method == "both"][0]
    assert both.llm_calls <= rep.n_test
    md = (tmp_path / "out" / "eval_2026-09-14.md").read_text(encoding="utf-8")
    assert "| llm |" in md and "F1" in md
    data = json.loads((tmp_path / "out" / "eval_2026-09-14.json").read_text(encoding="utf-8"))
    assert data["n_test"] == rep.n_test and len(data["results"]) == 3


class FlakyLLMProvider(FakeProvider):
    """指定回数まで RuntimeError を投げてから正常応答を返す（レート制限を模す）。"""

    def __init__(self, fail_first_n: int, dim: int = 4):
        super().__init__(dim=dim)
        self._fail_first_n = fail_first_n
        self._n = 0

    def generate(self, prompt, schema):
        self._n += 1
        self.calls.append(prompt)
        if self._n <= self._fail_first_n:
            raise RuntimeError("boom")
        return {"verdict": "yes", "reason": "ok"}


def test_evaluate_excludes_errored_rows_from_confusion_matrix(tmp_path: Path):
    vault = _vault(tmp_path)
    v = Vault(vault)
    rows = extract_candidates(v)
    rows = rows + perturb(rows, v, seed=1)
    labels = tmp_path / "labels.jsonl"
    write_labels(labels, rows)
    provider = FlakyLLMProvider(fail_first_n=1)
    rep = run_eval(vault, labels, provider, ("llm",), seed=2,
                   embed_cache_path=tmp_path / "c.sqlite", out_dir=tmp_path / "out", date="2026-09-14")
    llm = rep.results[0]
    assert llm.errors == 1
    scored = llm.metrics.tp + llm.metrics.fp + llm.metrics.fn + llm.metrics.tn
    assert scored == rep.n_test - 1


def test_recall_by_perturbation_has_recall_and_n_per_kind(tmp_path: Path):
    vault = _vault(tmp_path)
    v = Vault(vault)
    rows = extract_candidates(v)
    rows = rows + perturb(rows, v, seed=1)
    labels = tmp_path / "labels.jsonl"
    write_labels(labels, rows)
    rep = run_eval(vault, labels, OracleProvider(), ("embedding",), seed=2,
                   embed_cache_path=tmp_path / "c.sqlite", out_dir=tmp_path / "out", date="2026-09-14")
    for kind, stats in rep.results[0].recall_by_perturbation.items():
        assert set(stats.keys()) == {"recall", "n"}
        assert isinstance(stats["n"], int) and stats["n"] >= 0
        assert 0.0 <= stats["recall"] <= 1.0


def test_threshold_derived_from_tune_only(tmp_path: Path):
    vault = _vault(tmp_path)
    v = Vault(vault)
    para_text = v.source_paragraphs("10_sources/統計.md")[0].text

    rows = [
        LabelRow("r1", "S1", "10_sources/統計.md", 1, "supported", "original", None, False),
        LabelRow("r2", "S2", "10_sources/統計.md", 1, "unsupported", "original", None, False),
        LabelRow("r3", "S3", "10_sources/統計.md", 1, "supported", "original", None, False),
        LabelRow("r4", "S4", "10_sources/統計.md", 1, "unsupported", "original", None, False),
    ]
    seed = 2
    tune, test = split_rows(rows, seed)
    assert len(tune) == 2 and len(test) == 2

    def vec_for(s: float) -> list[float]:
        return [s, max(0.0, 1 - s * s) ** 0.5]

    tune_sup = next(r for r in tune if r.label == "supported")
    tune_uns = next(r for r in tune if r.label == "unsupported")
    test_sup = next(r for r in test if r.label == "supported")
    test_uns = next(r for r in test if r.label == "unsupported")

    table = {
        para_text: [1.0, 0.0],
        tune_sup.text: vec_for(0.9), tune_uns.text: vec_for(0.1),
        test_sup.text: vec_for(0.97), test_uns.text: vec_for(0.93),
    }

    class ScoreProvider(FakeProvider):
        def embed(self, texts):
            return [table[t] for t in texts]

    labels = tmp_path / "labels.jsonl"
    write_labels(labels, rows)
    rep = run_eval(vault, labels, ScoreProvider(), ("embedding",), seed=seed,
                   embed_cache_path=tmp_path / "c.sqlite", out_dir=tmp_path / "out", date="2026-09-14")
    tune_only_t, _ = best_threshold([0.9, 0.1], ["supported", "unsupported"])
    test_only_t, _ = best_threshold([0.97, 0.93], ["supported", "unsupported"])
    assert tune_only_t != test_only_t
    assert rep.results[0].threshold == tune_only_t


def test_run_eval_raises_on_empty_labels(tmp_path: Path):
    vault = _vault(tmp_path)
    labels = tmp_path / "labels.jsonl"
    labels.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="正解データが空です"):
        run_eval(vault, labels, FakeProvider(), ("embedding",), seed=1,
                 embed_cache_path=tmp_path / "c.sqlite", out_dir=tmp_path / "out")


def test_unknown_method_raises_before_any_provider_call(tmp_path: Path):
    vault = _vault(tmp_path)
    v = Vault(vault)
    rows = extract_candidates(v)
    labels = tmp_path / "labels.jsonl"
    write_labels(labels, rows)
    provider = FakeProvider()
    with pytest.raises(ValueError, match="未知の方式"):
        run_eval(vault, labels, provider, ("embedding", "bogus"), seed=1,
                 embed_cache_path=tmp_path / "c.sqlite", out_dir=tmp_path / "out")
    assert provider.calls == []
