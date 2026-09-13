import json
import shutil
from pathlib import Path

from vault_lint.eval.labels import extract_candidates, perturb, write_labels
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
