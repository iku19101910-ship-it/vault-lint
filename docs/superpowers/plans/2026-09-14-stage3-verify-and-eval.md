# vault-lint 段階3 実装計画（裏付け照合と評価）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 出典印のある文（`cited`）について、印の先の段落と本当に対応しているかを「埋め込み類似度」「LLM判定」「両方」の3方式で判定し（`supported` / `unsupported`）、日本語Wikipedia機械学習分野から作った正解データで精度・再現率・F1と費用を出して報告できる状態にする。

**Architecture:** `lint/verify.py` が `cited` の finding を受け取り、段落本文と照合して `supported` / `unsupported` に分ける。埋め込みは `llm/embed_cache.py`（sqlite）でキャッシュする。`eval/` に Wikipedia 取得、正解候補の抽出、意図的な誤り（摂動）の生成、指標計算、実行本体を置く。評価は vault のノートを経由せず、正解データの（文, 段落）の組に対して直接 verify を回す。

**Tech Stack:** Python 3.13、pytest、stdlib の `sqlite3` / `urllib`、`Provider.embed`（Gemini）。Chroma は使わない（下記 Global Constraints）

**Spec:** `docs/superpowers/specs/2026-09-14-vault-lint-design.md`（§4.4 lint、§4.5 eval、§5、§6）

## Global Constraints

- Python 3.13、仮想環境 `.venv`、テストは `.venv/Scripts/python -m pytest -q`（カバレッジゲート 80%）。`GOOGLE_API_KEY` がこの機械では export されているので、キー無しを前提とするテストは `GEMINI_API_KEY` と `GOOGLE_API_KEY` の両方を delenv する
- 判定の kind: `supported`（裏付けあり）、`unsupported`（裏付けなし）。`cited` は照合を行わないときだけ残る。`unsupported` は CLI の失敗種別に入れる
- 照合方式 `--verify none | embedding | llm | both`。`both` は類似度が閾値未満のものだけ LLM に回す。閾値の既定は 0.75（eval で決め直す）
- 埋め込みのキャッシュは `reports/embed_cache.sqlite`（`state.json` とは分ける）。同じ文字列を二度計算しない。キーは `sha256(model + "\n" + text)`
- **仕様からの変更（本計画で確定）**: 仕様 §4.2 の「Chroma にキャッシュ」は sqlite に置き換える。理由は依存を増やさず、決定的で、テストが速いこと。仕様 §4.2 を本計画の Task 1 で修正する
- Wikipedia の取得は MediaWiki API（`https://ja.wikipedia.org/w/api.php`）を `urllib` で叩く。User-Agent を必ず付ける（`vault-lint/0.1 (https://github.com/iku19101910-ship-it/vault-lint)`）。本文は `prop=extracts&explaintext=1`。各資料の frontmatter に `source_url`、`license: CC BY-SA 4.0`、`retrieved` を入れる。テストはネットワークに出ない（`urlopen` を差し替える）
- 正解データ `data/eval/labels.jsonl` の1行: `{"id", "text", "source_rel", "paragraph", "label": "supported"|"unsupported", "origin": "original"|"perturbed", "perturbation": null|"shift_paragraph"|"swap_number"|"swap_sentence", "human_checked": bool}`
- eval は正解データを `seed` で 50/50 に分け、前半（tune）で閾値を選び、後半（test）で指標を出す。指標は方式ごとに precision / recall / F1（正例 = `unsupported` を見つけること）と、LLM 呼び出し回数
- 黙って空結果にしない。失敗は原因を出して止めるか、件数付きで報告に残す
- コミットメッセージは `<type>: <説明>`

---

## ファイル構成（追加分）

```
src/vault_lint/
  llm/embed_cache.py        sqlite キャッシュ付き埋め込み
  lint/verify.py            cited → supported / unsupported
  lint/runner.py            run_lint に verify を組み込む（変更）
  lint/report.py            kind の並びとラベル追加（変更）
  eval/__init__.py
  eval/wikipedia.py         カテゴリ→記事→Markdown 資料
  eval/labels.py            候補抽出・摂動・読み書き
  eval/metrics.py           precision / recall / F1、閾値探索
  eval/runner.py            run_eval
  cli.py                    lint --verify、eval fetch/candidates/perturb/run（変更）
tests/
  test_embed_cache.py, test_verify.py, test_eval_wikipedia.py, test_eval_labels.py,
  test_eval_metrics.py, test_eval_runner.py, test_cli_eval.py
data/eval/                  Wikipedia 資料と正解データ（fetch 後にコミットする。ライセンス表記付き）
```

---

### Task 1: 埋め込みキャッシュと仕様の修正

**Files:**
- Create: `src/vault_lint/llm/embed_cache.py`
- Modify: `docs/superpowers/specs/2026-09-14-vault-lint-design.md` §4.2（Chroma → sqlite）
- Test: `tests/test_embed_cache.py`

**Interfaces:**
- `class EmbedCache(path: Path, provider: Provider, model_tag: str = "default")`
  - `embed(texts: list[str]) -> list[list[float]]` … キャッシュにあるものは読み、無いものだけ `provider.embed` にまとめて渡し、保存して返す。順序は入力と同じ
  - `misses: int`（この instance で provider に渡した件数の合計）
  - `close()`、コンテキストマネージャ対応
- `cosine(a: list[float], b: list[float]) -> float` … 零ベクトルなら 0.0

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_embed_cache.py`:
```python
from pathlib import Path

from vault_lint.llm.embed_cache import EmbedCache, cosine
from vault_lint.llm.provider import FakeProvider


def test_cosine():
    assert abs(cosine([1.0, 0.0], [1.0, 0.0]) - 1.0) < 1e-9
    assert abs(cosine([1.0, 0.0], [0.0, 1.0])) < 1e-9
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_cache_hits_and_misses_preserve_order(tmp_path: Path):
    provider = FakeProvider(dim=4)
    with EmbedCache(tmp_path / "c.sqlite", provider) as cache:
        first = cache.embed(["a", "b"])
        assert cache.misses == 2
        second = cache.embed(["b", "c", "a"])
        assert cache.misses == 3
        assert second[0] == first[1] and second[2] == first[0]
        assert len(second[1]) == 4


def test_cache_persists_across_instances(tmp_path: Path):
    p = tmp_path / "c.sqlite"
    with EmbedCache(p, FakeProvider(dim=4)) as c1:
        v = c1.embed(["x"])[0]
    with EmbedCache(p, FakeProvider(dim=4)) as c2:
        assert c2.embed(["x"])[0] == v
        assert c2.misses == 0


def test_model_tag_separates_entries(tmp_path: Path):
    p = tmp_path / "c.sqlite"
    with EmbedCache(p, FakeProvider(dim=4), model_tag="m1") as c1:
        c1.embed(["x"])
    with EmbedCache(p, FakeProvider(dim=4), model_tag="m2") as c2:
        c2.embed(["x"])
        assert c2.misses == 1


def test_empty_input(tmp_path: Path):
    with EmbedCache(tmp_path / "c.sqlite", FakeProvider()) as c:
        assert c.embed([]) == []
        assert c.misses == 0
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_embed_cache.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/llm/embed_cache.py`:
```python
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from pathlib import Path

from vault_lint.llm.provider import Provider


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class EmbedCache:
    """sqlite に埋め込みをキャッシュする。同じ (model_tag, text) を二度計算しない。"""

    def __init__(self, path: Path, provider: Provider, model_tag: str = "default") -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._provider = provider
        self._tag = model_tag
        self._conn = sqlite3.connect(self._path)
        self._conn.execute("CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector TEXT NOT NULL)")
        self._conn.commit()
        self.misses = 0

    def _key(self, text: str) -> str:
        return hashlib.sha256(f"{self._tag}\n{text}".encode("utf-8")).hexdigest()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        keys = [self._key(t) for t in texts]
        placeholders = ",".join("?" for _ in keys)
        rows = self._conn.execute(
            f"SELECT key, vector FROM embeddings WHERE key IN ({placeholders})", keys
        ).fetchall()
        found = {k: json.loads(v) for k, v in rows}
        missing = [(k, t) for k, t in zip(keys, texts) if k not in found]
        # 同じ文が入力に複数回あっても provider には1回だけ渡す
        unique: dict[str, str] = {}
        for k, t in missing:
            unique.setdefault(k, t)
        if unique:
            vectors = self._provider.embed(list(unique.values()))
            if len(vectors) != len(unique):
                raise ValueError(f"埋め込みの件数が一致しません: 要求 {len(unique)} / 応答 {len(vectors)}")
            self.misses += len(unique)
            for k, vec in zip(unique.keys(), vectors):
                found[k] = list(vec)
                self._conn.execute(
                    "INSERT OR REPLACE INTO embeddings (key, vector) VALUES (?, ?)", (k, json.dumps(vec))
                )
            self._conn.commit()
        return [found[k] for k in keys]

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "EmbedCache":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
```

仕様 §4.2 の「埋め込みはChromaにキャッシュし、同じ文を二度計算しない」を「埋め込みは sqlite（`reports/embed_cache.sqlite`）にキャッシュし、同じ文を二度計算しない。Chroma は使わない（依存を増やさず決定的にするため）」に書き換える。

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_embed_cache.py -q`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/llm/embed_cache.py tests/test_embed_cache.py docs/superpowers/specs/2026-09-14-vault-lint-design.md
git commit -m "feat: sqlite の埋め込みキャッシュを追加し、仕様の Chroma を sqlite に改める"
```

---

### Task 2: 裏付け照合（verify）

**Files:**
- Create: `src/vault_lint/lint/verify.py`
- Test: `tests/test_verify.py`

**Interfaces:**
- `VERIFY_SCHEMA: dict` … `{"verdict": "yes"|"no"|"partial", "reason": str}`
- `build_verify_prompt(sentence: str, paragraphs: list[str]) -> str`
- `judge_pair(sentence: str, paragraphs: list[str], method: str, threshold: float, cache: EmbedCache | None, provider: Provider | None) -> tuple[str, float | None, str]` … 戻り値 `(kind, score, detail)`。kind は `supported` / `unsupported`
  - `embedding`: 文と各段落の cosine の最大値 ≥ threshold なら supported。score は最大値。detail `"embedding max=0.83 (p2)"`
  - `llm`: `provider.generate` の verdict が `yes` なら supported、`partial` も supported 扱い、`no` なら unsupported。score は None。detail `"llm: no — <reason>"`
  - `both`: embedding で ≥ threshold なら supported（LLM を呼ばない）。未満なら llm。detail に両方書く
  - 応答が壊れていたら（verdict が3値以外、または RuntimeError）`unsupported` ではなく `ValueError` を投げる（呼び出し側が件数付きで報告）
- `verify_findings(vault: Vault, findings: list[LintFinding], method: str, threshold: float, cache: EmbedCache | None, provider: Provider | None) -> tuple[list[LintFinding], VerifyStats]` … `cited` のものだけ判定して置き換える。他はそのまま。段落本文は `vault.source_paragraphs(source_rel)[n-1].text`。`VerifyStats(checked: int, llm_calls: int, embed_misses: int, errors: int)`。判定中の ValueError は `detail` に理由を入れた `verify_error` の finding にして続行
- `method == "none"` なら何もしない

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_verify.py`:
```python
from pathlib import Path

import pytest

from vault_lint.lint.citations import classify_citations
from vault_lint.lint.verify import VERIFY_SCHEMA, build_verify_prompt, judge_pair, verify_findings
from vault_lint.llm.embed_cache import EmbedCache
from vault_lint.llm.provider import FakeProvider
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


class VecProvider(FakeProvider):
    """文字列ごとに固定ベクトルを返す。似た文は似たベクトルにする。"""
    TABLE = {
        "近い文。": [1.0, 0.0], "段落A": [0.98, 0.2], "遠い文。": [0.0, 1.0], "段落B": [0.0, 1.0],
    }

    def embed(self, texts):
        return [self.TABLE.get(t, [0.5, 0.5]) for t in texts]


def test_prompt_and_schema():
    p = build_verify_prompt("文。", ["p1 本文", "p2 本文"])
    assert "文。" in p and "p1 本文" in p and "p2 本文" in p
    assert VERIFY_SCHEMA["properties"]["verdict"]["enum"] == ["yes", "no", "partial"]


def test_embedding_supported_and_unsupported(tmp_path: Path):
    cache = EmbedCache(tmp_path / "c.sqlite", VecProvider())
    kind, score, detail = judge_pair("近い文。", ["段落A"], "embedding", 0.75, cache, None)
    assert kind == "supported" and score is not None and score > 0.9 and "embedding" in detail
    kind, score, _ = judge_pair("近い文。", ["段落B"], "embedding", 0.75, cache, None)
    assert kind == "unsupported" and score < 0.75


def test_llm_verdicts(tmp_path: Path):
    p = FakeProvider(responses=[{"verdict": "yes", "reason": "r"}, {"verdict": "no", "reason": "違う"}, {"verdict": "partial", "reason": "半分"}])
    assert judge_pair("文。", ["段落"], "llm", 0.75, None, p)[0] == "supported"
    k, s, d = judge_pair("文。", ["段落"], "llm", 0.75, None, p)
    assert k == "unsupported" and s is None and "違う" in d
    assert judge_pair("文。", ["段落"], "llm", 0.75, None, p)[0] == "supported"


def test_llm_bad_response_raises(tmp_path: Path):
    p = FakeProvider(responses=[{"verdict": "maybe", "reason": ""}])
    with pytest.raises(ValueError, match="verdict"):
        judge_pair("文。", ["段落"], "llm", 0.75, None, p)


def test_both_skips_llm_when_similar(tmp_path: Path):
    p = FakeProvider(responses=[{"verdict": "no", "reason": "x"}])
    cache = EmbedCache(tmp_path / "c.sqlite", VecProvider())
    kind, _, _ = judge_pair("近い文。", ["段落A"], "both", 0.75, cache, p)
    assert kind == "supported" and p.calls == []
    kind, _, detail = judge_pair("遠い文。", ["段落A"], "both", 0.75, cache, p)
    assert kind == "unsupported" and len(p.calls) == 1 and "llm" in detail and "embedding" in detail


def test_verify_findings_replaces_cited_only(tmp_path: Path):
    v = Vault(FIXTURE)
    note = v.read_note("20_summaries/機械学習の概要.md")
    findings = classify_citations(v, note)
    p = FakeProvider(responses=[{"verdict": "yes", "reason": ""}, {"verdict": "no", "reason": "違う"}])
    out, stats = verify_findings(v, findings, "llm", 0.75, None, p)
    kinds = [f.kind for f in out]
    assert kinds.count("cited") == 0
    assert kinds.count("supported") == 1 and kinds.count("unsupported") == 1
    assert kinds.count("uncited") == 2 and kinds.count("broken_citation") == 1
    assert stats.checked == 2 and stats.llm_calls == 2 and stats.errors == 0
    sup = [f for f in out if f.kind == "unsupported"][0]
    assert sup.citations and sup.detail.startswith("llm")


def test_verify_findings_none_is_noop_and_errors_are_recorded(tmp_path: Path):
    v = Vault(FIXTURE)
    findings = classify_citations(v, v.read_note("20_summaries/機械学習の概要.md"))
    out, stats = verify_findings(v, findings, "none", 0.75, None, None)
    assert out == findings and stats.checked == 0
    p = FakeProvider(responses=[])  # 応答が尽きて RuntimeError
    out, stats = verify_findings(v, findings, "llm", 0.75, None, p)
    assert stats.errors == 2 and [f.kind for f in out].count("verify_error") == 2
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_verify.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/lint/verify.py`:
```python
from __future__ import annotations

from dataclasses import dataclass, replace

from vault_lint.llm.embed_cache import EmbedCache, cosine
from vault_lint.llm.provider import Provider
from vault_lint.models import LintFinding
from vault_lint.vault.repo import Vault

METHODS = ("none", "embedding", "llm", "both")
DEFAULT_THRESHOLD = 0.75

VERIFY_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["yes", "no", "partial"],
                    "description": "yes: 段落だけで文の内容が裏付けられる / partial: 一部だけ / no: 裏付けられない、または矛盾する"},
        "reason": {"type": "string", "description": "判定理由を1文で"},
    },
    "required": ["verdict", "reason"],
}

_PROMPT = """次の「文」が、次の「段落」だけを根拠にして正しいと言えるかを判定してください。
一般知識や推測は使わず、段落に書かれていることだけで判断します。
- yes: 段落の内容だけで文が裏付けられる
- partial: 文の一部だけが裏付けられる
- no: 段落に書かれていない、または段落と矛盾する
JSON で verdict と reason を返してください。

## 文
{sentence}

## 段落
{paragraphs}
"""


@dataclass
class VerifyStats:
    checked: int = 0
    llm_calls: int = 0
    embed_misses: int = 0
    errors: int = 0


def build_verify_prompt(sentence: str, paragraphs: list[str]) -> str:
    body = "\n\n".join(f"[{i + 1}] {p}" for i, p in enumerate(paragraphs))
    return _PROMPT.format(sentence=sentence, paragraphs=body)


def _embedding_score(sentence: str, paragraphs: list[str], cache: EmbedCache) -> tuple[float, int]:
    vectors = cache.embed([sentence, *paragraphs])
    scores = [cosine(vectors[0], v) for v in vectors[1:]]
    best = max(range(len(scores)), key=lambda i: scores[i])
    return scores[best], best + 1


def _llm_verdict(sentence: str, paragraphs: list[str], provider: Provider) -> tuple[str, str]:
    data = provider.generate(build_verify_prompt(sentence, paragraphs), VERIFY_SCHEMA)
    verdict = data.get("verdict") if isinstance(data, dict) else None
    if verdict not in ("yes", "no", "partial"):
        raise ValueError(f"LLM の verdict が不正です: {verdict!r}")
    return verdict, str(data.get("reason", "")).strip()


def judge_pair(
    sentence: str, paragraphs: list[str], method: str, threshold: float,
    cache: EmbedCache | None, provider: Provider | None,
) -> tuple[str, float | None, str]:
    if method not in ("embedding", "llm", "both"):
        raise ValueError(f"未知の照合方式です: {method}")
    if method in ("embedding", "both"):
        if cache is None:
            raise ValueError("embedding 方式には EmbedCache が必要です")
        score, idx = _embedding_score(sentence, paragraphs, cache)
        emb_detail = f"embedding max={score:.2f} (段落{idx}, 閾値{threshold:.2f})"
        if method == "embedding" or score >= threshold:
            kind = "supported" if score >= threshold else "unsupported"
            return kind, score, emb_detail
    else:
        score, emb_detail = None, ""
    if provider is None:
        raise ValueError("llm 方式には Provider が必要です")
    verdict, reason = _llm_verdict(sentence, paragraphs, provider)
    kind = "unsupported" if verdict == "no" else "supported"
    llm_detail = f"llm: {verdict} — {reason}" if reason else f"llm: {verdict}"
    detail = f"{llm_detail}; {emb_detail}" if emb_detail else llm_detail
    return kind, score, detail


def _paragraph_texts(vault: Vault, finding: LintFinding) -> list[str]:
    texts = []
    for c in finding.citations:
        paragraphs = vault.source_paragraphs(c.source_rel)
        texts.append(paragraphs[c.paragraph - 1].text)
    return texts


def verify_findings(
    vault: Vault, findings: list[LintFinding], method: str, threshold: float,
    cache: EmbedCache | None, provider: Provider | None,
) -> tuple[list[LintFinding], VerifyStats]:
    stats = VerifyStats()
    if method == "none":
        return list(findings), stats
    out: list[LintFinding] = []
    misses_before = cache.misses if cache else 0
    calls_before = len(getattr(provider, "calls", [])) if provider else 0
    for f in findings:
        if f.kind != "cited":
            out.append(f)
            continue
        stats.checked += 1
        try:
            kind, score, detail = judge_pair(f.text, _paragraph_texts(vault, f), method, threshold, cache, provider)
            out.append(replace(f, kind=kind, score=score, detail=detail))
        except (ValueError, RuntimeError, OSError) as e:
            stats.errors += 1
            out.append(replace(f, kind="verify_error", detail=f"照合できませんでした: {e}"))
    stats.embed_misses = (cache.misses - misses_before) if cache else 0
    stats.llm_calls = (len(getattr(provider, "calls", [])) - calls_before) if provider else 0
    return out, stats
```

注: `llm_calls` は `FakeProvider.calls` に依存している。Task 3 で `GeminiProvider` にも `calls: list[str]` を持たせ、`generate` のたびに prompt を追記する（テストは Task 3）。

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_verify.py -q`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/lint/verify.py tests/test_verify.py
git commit -m "feat: cited 文の裏付け照合（embedding / llm / both）を追加"
```

---

### Task 3: lint への組み込みと CLI（`--verify`）

**Files:**
- Modify: `src/vault_lint/lint/runner.py`, `src/vault_lint/lint/report.py`, `src/vault_lint/cli.py`, `src/vault_lint/llm/gemini.py`
- Test: `tests/test_cli.py`（追記）、`tests/test_report.py`（追記）、`tests/test_gemini.py`（追記）

**Interfaces:**
- `run_lint(vault_root, reports_dir, date=None, verify: str = "none", threshold: float = DEFAULT_THRESHOLD, provider: Provider | None = None, embed_cache_path: Path | None = None) -> LintResult` … verify が none 以外なら `classify_citations` の後に `verify_findings` を通す。`provider` は llm/both で必須、embedding/both は `EmbedCache(embed_cache_path or reports_dir/"embed_cache.sqlite", provider)`。`LintResult.counts` に加えて JSON に `"verify": {"method", "threshold", "checked", "llm_calls", "embed_misses", "errors"}` を書く
- `report.py`: `_ORDER` を `("uncited", "unsupported", "broken_citation", "broken_link", "ambiguous_link", "verify_error", "orphan", "duplicate", "parse_error", "supported", "cited")` にし、`_LABEL` に `unsupported: 裏付けのない文`、`verify_error: 照合できなかった文`、`supported` は一覧に載せない（cited と同様）
- `cli.py`: `lint` に `--verify {none,embedding,llm,both}`（既定 none）、`--threshold FLOAT`、`--provider {gemini,fake}`、`--env-file`。`_ALL_KINDS` に `unsupported`, `supported`, `verify_error` を追加、`_FAIL_KINDS` に `unsupported`, `verify_error` を追加。出力に `照合: method=… checked=… llm_calls=…` の1行
- `GeminiProvider` に `self.calls: list[str] = []` を持たせ、`generate` の先頭で `self.calls.append(prompt)`

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_cli.py` に追記:
```python
def test_lint_verify_llm_with_fake_provider(tmp_path: Path, capsys, monkeypatch):
    from vault_lint import cli
    from vault_lint.llm.provider import FakeProvider
    vault = _copy_vault(tmp_path)
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(
        responses=[{"verdict": "yes", "reason": ""}] * 10))
    code = main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--date", "2026-09-14",
                 "--verify", "llm", "--provider", "fake"])
    out = capsys.readouterr().out
    assert "supported: 5" in out and "cited: 0" in out and "照合: method=llm" in out
    data = json.loads((tmp_path / "reports" / "lint_2026-09-14.json").read_text(encoding="utf-8"))
    assert data["verify"]["method"] == "llm" and data["verify"]["checked"] == 5
    assert code == 1  # uncited が残っている


def test_lint_verify_embedding_uses_cache_file(tmp_path: Path, monkeypatch):
    from vault_lint import cli
    from vault_lint.llm.provider import FakeProvider
    vault = _copy_vault(tmp_path)
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(dim=4))
    main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--verify", "embedding",
          "--provider", "fake", "--threshold", "0.5"])
    assert (tmp_path / "reports" / "embed_cache.sqlite").exists()


def test_lint_verify_requires_provider_config(tmp_path: Path, capsys, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    vault = _copy_vault(tmp_path)
    code = main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--verify", "llm"])
    assert code == 2 and "GEMINI_API_KEY" in capsys.readouterr().err
```

`tests/test_report.py` に追記:
```python
def test_markdown_lists_unsupported_but_not_supported():
    fs = [
        LintFinding("supported", "20_summaries/a.md", 7, "良い文。", "embedding max=0.9"),
        LintFinding("unsupported", "20_summaries/a.md", 8, "悪い文。", "llm: no — 段落にない"),
        LintFinding("verify_error", "20_summaries/a.md", 9, "困る文。", "照合できませんでした: x"),
    ]
    md = render_markdown(build_result(fs, "2026-09-14"))
    assert "悪い文。" in md and "困る文。" in md and "良い文。" not in md
    assert "unsupported: 1" in md and "supported: 1" in md
```

`tests/test_gemini.py` に追記（既存のダミークライアントの作り方に合わせる）:
```python
def test_gemini_records_calls(monkeypatch):
    # 既存テストと同じ方法で google.genai.Client をダミーに差し替え、generate が JSON を返すようにする
    ...
    assert provider.calls == ["prompt"]
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_cli.py tests/test_report.py tests/test_gemini.py -q`
Expected: 新規テストが FAIL

- [ ] **Step 3: 実装**

`src/vault_lint/lint/runner.py`:
```python
from __future__ import annotations

from dataclasses import asdict
from datetime import date as _date
from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.lint.report import build_result, write_reports
from vault_lint.lint.structure import check_structure
from vault_lint.lint.verify import DEFAULT_THRESHOLD, VerifyStats, verify_findings
from vault_lint.llm.embed_cache import EmbedCache
from vault_lint.llm.provider import Provider
from vault_lint.models import LintFinding, LintResult
from vault_lint.vault.repo import Vault


def run_lint(
    vault_root: Path, reports_dir: Path, date: str | None = None,
    verify: str = "none", threshold: float = DEFAULT_THRESHOLD,
    provider: Provider | None = None, embed_cache_path: Path | None = None,
) -> LintResult:
    vault = Vault(vault_root)
    reports_dir = Path(reports_dir)
    findings: list[LintFinding] = []
    for rel in vault.iter_rels():
        try:
            note = vault.read_note(rel)
            findings.extend(classify_citations(vault, note))
        except (ValueError, OSError) as e:
            findings.append(LintFinding(kind="parse_error", note_rel=rel, line_no=0, text="", detail=str(e)))
    stats = VerifyStats()
    if verify != "none":
        if provider is None:
            raise ValueError("照合には provider が必要です")
        cache = None
        if verify in ("embedding", "both"):
            cache = EmbedCache(embed_cache_path or reports_dir / "embed_cache.sqlite", provider)
        try:
            findings, stats = verify_findings(vault, findings, verify, threshold, cache, provider)
        finally:
            if cache is not None:
                cache.close()
    findings.extend(check_structure(vault))
    result = build_result(findings, date or _date.today().isoformat())
    extra = {"verify": {"method": verify, "threshold": threshold, **asdict(stats)}}
    write_reports(result, vault, reports_dir, extra=extra)
    return result
```

`report.py` の `write_reports` に `extra: dict | None = None` を足し、payload に `**(extra or {})` を混ぜる。`_ORDER` / `_LABEL` は Interfaces の通り。`render_markdown` の一覧除外は `kind in ("cited", "supported")`。

`cli.py` の lint 引数と `_cmd_lint`:
```python
    lint.add_argument("--verify", default="none", choices=("none", "embedding", "llm", "both"))
    lint.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    lint.add_argument("--provider", default="gemini", choices=("gemini", "fake"))
    lint.add_argument("--env-file", type=Path, default=None)
```
```python
def _cmd_lint(args: argparse.Namespace) -> int:
    provider = None
    if args.verify != "none":
        _load_env(args.env_file)
        provider = get_provider(args.provider)
    result = run_lint(args.vault, args.reports, args.date, verify=args.verify, threshold=args.threshold, provider=provider)
    for kind in _ALL_KINDS:
        print(f"{kind}: {result.counts.get(kind, 0)}")
    if args.verify != "none":
        v = _read_verify_stats(args.reports, result.date)
        print(f"照合: method={v['method']} checked={v['checked']} llm_calls={v['llm_calls']} embed_misses={v['embed_misses']} errors={v['errors']}")
    print(f"報告: {args.vault / '90_system' / 'lint_report.md'}")
    return 1 if any(result.counts.get(k, 0) for k in _FAIL_KINDS) else 0
```
`_read_verify_stats` は `reports/lint_<date>.json` を読んで `verify` を返す小さな関数。`_ALL_KINDS` / `_FAIL_KINDS` は Interfaces の通り。`main` の except tuple に `ConfigError` が既に入っていることを確認する。

`gemini.py`: `__init__` に `self.calls: list[str] = []`、`generate` の先頭に `self.calls.append(prompt)`。

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest -q`
Expected: 全件 passed、ゲート通過

- [ ] **Step 5: Commit**

```bash
git add src tests
git commit -m "feat: lint に --verify（embedding / llm / both）を追加し、報告に照合統計を出す"
```

---

### Task 4: Wikipedia 取得

**Files:**
- Create: `src/vault_lint/eval/__init__.py`, `src/vault_lint/eval/wikipedia.py`
- Test: `tests/test_eval_wikipedia.py`

**Interfaces:**
- `USER_AGENT = "vault-lint/0.1 (https://github.com/iku19101910-ship-it/vault-lint)"`
- `list_category_members(category: str, limit: int, fetch=urlopen_json) -> list[str]` … `list=categorymembers&cmtype=page&cmnamespace=0`、`cmcontinue` を辿って limit 件まで。`category` は「機械学習」のように接頭辞なしで受け、`Category:` を付ける
- `fetch_extract(title: str, fetch=urlopen_json) -> tuple[str, str]` … `(本文, 正規化タイトル)`。`prop=extracts&explaintext=1&exsectionformat=plain`
- `article_to_markdown(title: str, text: str, url: str, retrieved: str) -> str` … frontmatter（`type: source`, `status: reviewed`, `created`, `updated`, `sources: []`, `tags: [wikipedia, 機械学習]`, `source_url`, `license: CC BY-SA 4.0`, `retrieved`）+ `# title` + 本文。本文の空行で段落を分ける形はそのまま（extracts は段落を空行で区切る）。見出し行（extracts の `== 見出し ==`）は `## 見出し` に変換
- `fetch_category(category: str, limit: int, out_dir: Path, retrieved: str, fetch=urlopen_json) -> list[Path]` … `out_dir/10_sources/<sanitized title>.md` に書く。既にあるものは上書きしない（件数を返す）。本文が 500 文字未満の記事は飛ばす
- `urlopen_json(params: dict) -> dict` … `urllib.request` で GET、`User-Agent` 付き、`format=json&formatversion=2`

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_eval_wikipedia.py`:
```python
from pathlib import Path

from vault_lint.eval.wikipedia import article_to_markdown, fetch_category, fetch_extract, list_category_members
from vault_lint.vault.frontmatter import split_frontmatter
from vault_lint.vault.paragraphs import split_paragraphs


def _fake_fetch_factory(pages: dict[str, str], members: list[str]):
    calls = []

    def fetch(params: dict) -> dict:
        calls.append(params)
        if params.get("list") == "categorymembers":
            assert params["cmtitle"].startswith("Category:")
            if "cmcontinue" not in params:
                return {"query": {"categorymembers": [{"title": t} for t in members[:2]]}, "continue": {"cmcontinue": "x"}}
            return {"query": {"categorymembers": [{"title": t} for t in members[2:]]}}
        if params.get("prop") == "extracts":
            t = params["titles"]
            return {"query": {"pages": [{"title": t, "extract": pages[t]}]}}
        raise AssertionError(params)

    return fetch, calls


def test_list_category_members_follows_continue_and_limits():
    fetch, _ = _fake_fetch_factory({}, ["A", "B", "C", "D"])
    assert list_category_members("機械学習", 3, fetch=fetch) == ["A", "B", "C"]


def test_fetch_extract():
    fetch, _ = _fake_fetch_factory({"A": "本文。\n\n== 節 ==\n二段落目。"}, [])
    text, title = fetch_extract("A", fetch=fetch)
    assert title == "A" and text.startswith("本文。")


def test_article_to_markdown_has_license_frontmatter_and_paragraphs():
    md = article_to_markdown("A", "本文。\n\n== 節 ==\n二段落目。", "https://ja.wikipedia.org/wiki/A", "2026-09-14")
    fm, body, _ = split_frontmatter(md)
    assert fm["type"] == "source" and fm["license"] == "CC BY-SA 4.0" and fm["source_url"].endswith("/A")
    assert "## 節" in body
    ps = split_paragraphs(md)
    assert [p.text for p in ps] == ["本文。", "二段落目。"]


def test_fetch_category_writes_files_and_skips_short_and_existing(tmp_path: Path):
    long_text = "長い本文。" * 200
    fetch, _ = _fake_fetch_factory({"A": long_text, "B": "短い。", "C/D": long_text}, ["A", "B", "C/D"])
    written = fetch_category("機械学習", 10, tmp_path, "2026-09-14", fetch=fetch)
    names = sorted(p.name for p in written)
    assert names == ["A.md", "C_D.md"]
    assert (tmp_path / "10_sources" / "A.md").exists()
    again = fetch_category("機械学習", 10, tmp_path, "2026-09-14", fetch=fetch)
    assert again == []
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_wikipedia.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/eval/__init__.py` は空。

`src/vault_lint/eval/wikipedia.py`:
```python
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from vault_lint.compile.parse import sanitize_filename

API = "https://ja.wikipedia.org/w/api.php"
USER_AGENT = "vault-lint/0.1 (https://github.com/iku19101910-ship-it/vault-lint)"
MIN_CHARS = 500
_HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")

Fetch = Callable[[dict], dict]


def urlopen_json(params: dict) -> dict:
    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    req = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_category_members(category: str, limit: int, fetch: Fetch = urlopen_json) -> list[str]:
    titles: list[str] = []
    params = {"action": "query", "list": "categorymembers", "cmtitle": f"Category:{category}",
              "cmtype": "page", "cmnamespace": "0", "cmlimit": "50"}
    while len(titles) < limit:
        data = fetch(params)
        for m in data.get("query", {}).get("categorymembers", []):
            titles.append(m["title"])
            if len(titles) >= limit:
                break
        cont = data.get("continue", {}).get("cmcontinue")
        if not cont or len(titles) >= limit:
            break
        params = {**params, "cmcontinue": cont}
    return titles[:limit]


def fetch_extract(title: str, fetch: Fetch = urlopen_json) -> tuple[str, str]:
    data = fetch({"action": "query", "prop": "extracts", "explaintext": "1",
                  "exsectionformat": "wiki", "titles": title})
    pages = data.get("query", {}).get("pages", [])
    if not pages or "extract" not in pages[0]:
        raise ValueError(f"本文を取得できませんでした: {title}")
    return pages[0]["extract"], pages[0].get("title", title)


def _convert_headings(text: str) -> str:
    out = []
    for line in text.split("\n"):
        m = _HEADING.match(line.strip())
        if m:
            level = min(len(m.group(1)), 6)
            out.append(f"{'#' * level} {m.group(2)}")
        else:
            out.append(line)
    return "\n".join(out)


def article_to_markdown(title: str, text: str, url: str, retrieved: str) -> str:
    fm = (
        "---\n"
        "type: source\n"
        "status: reviewed\n"
        f"created: {retrieved}\n"
        f"updated: {retrieved}\n"
        "sources: []\n"
        "tags: [wikipedia, 機械学習]\n"
        f"source_url: {url}\n"
        "license: CC BY-SA 4.0\n"
        f"retrieved: {retrieved}\n"
        "---\n"
    )
    body = _convert_headings(text.strip())
    return f"{fm}# {title}\n\n{body}\n"


def fetch_category(category: str, limit: int, out_dir: Path, retrieved: str, fetch: Fetch = urlopen_json) -> list[Path]:
    sources = Path(out_dir) / "10_sources"
    sources.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for title in list_category_members(category, limit, fetch=fetch):
        path = sources / f"{sanitize_filename(title)}.md"
        if path.exists():
            continue
        text, canonical = fetch_extract(title, fetch=fetch)
        if len(text) < MIN_CHARS:
            continue
        url = "https://ja.wikipedia.org/wiki/" + urllib.parse.quote(canonical.replace(" ", "_"))
        path.write_text(article_to_markdown(canonical, text, url, retrieved), encoding="utf-8")
        written.append(path)
    return written
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_wikipedia.py -q`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/eval tests/test_eval_wikipedia.py
git commit -m "feat: 日本語Wikipedia のカテゴリ記事を資料として取得する機能を追加"
```

---

### Task 5: 正解データ（候補抽出・摂動・読み書き）

**Files:**
- Create: `src/vault_lint/eval/labels.py`
- Test: `tests/test_eval_labels.py`

**Interfaces:**
- `LabelRow(id: str, text: str, source_rel: str, paragraph: int, label: str, origin: str, perturbation: str | None, human_checked: bool)`
- `read_labels(path) -> list[LabelRow]`, `write_labels(path, rows) -> None`（jsonl）
- `extract_candidates(vault: Vault) -> list[LabelRow]` … LINT_FOLDERS の全ノートの `cited` 文（`classify_citations`）から、出典印が1つのものを `origin=original, label=supported, human_checked=False` で。id は `sha256(note_rel:line_no:text)[:12]`。出典印が複数ある文は最初の1つを使う
- `perturb(rows: list[LabelRow], vault: Vault, seed: int, ratio: float = 1.0) -> list[LabelRow]` … original 行から `round(len * ratio)` 件を選び、3種の摂動を巡回で適用して `label=unsupported, origin=perturbed` の行を作る（id は元の id + `-p`）
  - `shift_paragraph`: 同じ資料の別の段落番号に変える（段落が1つしかない資料は次の種類にフォールバック）
  - `swap_number`: 文中の最初の数字列を `+1` した値に置換（数字が無ければフォールバック）
  - `swap_sentence`: 別の資料を引用している行の文と入れ替える（別資料の行が無ければフォールバック）
  - 3種すべて適用不能なら飛ばす
- `split_rows(rows, seed) -> tuple[list[LabelRow], list[LabelRow]]` … id でシャッフルして半分に（tune, test）。両方に original と perturbed が入るよう、origin ごとに分けてから結合

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_eval_labels.py`:
```python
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
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_labels.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/eval/labels.py`:
```python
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
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_labels.py -q`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/eval/labels.py tests/test_eval_labels.py
git commit -m "feat: 評価用の正解候補の抽出・摂動・読み書きを追加"
```

---

### Task 6: 指標と閾値探索

**Files:**
- Create: `src/vault_lint/eval/metrics.py`
- Test: `tests/test_eval_metrics.py`

**Interfaces:**
- `Metrics(tp: int, fp: int, fn: int, tn: int)` with properties `precision`, `recall`, `f1`（分母 0 なら 0.0）、`accuracy`
- `score(pred: list[str], gold: list[str], positive: str = "unsupported") -> Metrics`
- `best_threshold(scores: list[float], gold: list[str], candidates: list[float] | None = None) -> tuple[float, Metrics]` … 各候補閾値で `unsupported = score < t` として F1 最大の t（同点なら小さい t）。candidates 既定は 0.50〜0.95 の 0.05 刻み

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_eval_metrics.py`:
```python
from vault_lint.eval.metrics import Metrics, best_threshold, score


def test_score_counts_and_rates():
    m = score(["unsupported", "supported", "unsupported", "supported"],
              ["unsupported", "unsupported", "supported", "supported"])
    assert (m.tp, m.fp, m.fn, m.tn) == (1, 1, 1, 1)
    assert m.precision == 0.5 and m.recall == 0.5 and m.f1 == 0.5 and m.accuracy == 0.5


def test_zero_division_is_zero():
    m = Metrics(0, 0, 0, 3)
    assert m.precision == 0.0 and m.recall == 0.0 and m.f1 == 0.0


def test_best_threshold_prefers_max_f1_then_smallest():
    scores = [0.9, 0.8, 0.6, 0.4]
    gold = ["supported", "supported", "unsupported", "unsupported"]
    t, m = best_threshold(scores, gold, candidates=[0.5, 0.7, 0.85])
    assert t == 0.7 and m.f1 == 1.0
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_metrics.py -q`
Expected: FAIL

- [ ] **Step 3: 実装**

`src/vault_lint/eval/metrics.py`:
```python
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Metrics:
    tp: int
    fp: int
    fn: int
    tn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    @property
    def accuracy(self) -> float:
        total = self.tp + self.fp + self.fn + self.tn
        return (self.tp + self.tn) / total if total else 0.0


def score(pred: list[str], gold: list[str], positive: str = "unsupported") -> Metrics:
    if len(pred) != len(gold):
        raise ValueError("pred と gold の長さが違います")
    tp = fp = fn = tn = 0
    for p, g in zip(pred, gold):
        if p == positive and g == positive:
            tp += 1
        elif p == positive:
            fp += 1
        elif g == positive:
            fn += 1
        else:
            tn += 1
    return Metrics(tp, fp, fn, tn)


def best_threshold(scores: list[float], gold: list[str], candidates: list[float] | None = None) -> tuple[float, Metrics]:
    candidates = candidates or [round(0.50 + 0.05 * i, 2) for i in range(10)]
    best_t, best_m = candidates[0], Metrics(0, 0, 0, 0)
    for t in candidates:
        pred = ["unsupported" if s < t else "supported" for s in scores]
        m = score(pred, gold)
        if m.f1 > best_m.f1:
            best_t, best_m = t, m
    return best_t, best_m
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_metrics.py -q`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/eval/metrics.py tests/test_eval_metrics.py
git commit -m "feat: 評価指標と閾値探索を追加"
```

---

### Task 7: eval の実行本体

**Files:**
- Create: `src/vault_lint/eval/runner.py`
- Test: `tests/test_eval_runner.py`

**Interfaces:**
- `EvalMethodResult(method: str, threshold: float, metrics: Metrics, llm_calls: int, embed_misses: int, errors: int)`
- `EvalReport(date: str, n_tune: int, n_test: int, results: tuple[EvalMethodResult, ...])`
- `run_eval(vault_root: Path, labels_path: Path, provider: Provider, methods: tuple[str, ...], seed: int, embed_cache_path: Path, out_dir: Path, date: str | None = None) -> EvalReport`
  - `split_rows` で tune/test に分割
  - `embedding` と `both` は tune で `best_threshold` を選ぶ（各行の類似度は `_embedding_score` 相当を直接計算。`verify.judge_pair` を `embedding` 方式・閾値 0 で呼んで score を取る）
  - test の各行について `judge_pair(row.text, [段落本文], method, threshold, cache, provider)` を呼び、`score` と突き合わせる。判定エラーは errors に数えて `supported` 扱い（見逃し側に倒す）
  - `out_dir/eval_<date>.md` と `eval_<date>.json` を書く。md には方式ごとの表（閾値、precision、recall、F1、LLM 呼び出し、エラー）と、摂動種別ごとの再現率

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_eval_runner.py`:
```python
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
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_runner.py -q`
Expected: FAIL

- [ ] **Step 3: 実装**

`src/vault_lint/eval/runner.py`:
```python
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date as _date
from pathlib import Path

from vault_lint.eval.labels import LabelRow, read_labels, split_rows
from vault_lint.eval.metrics import Metrics, best_threshold, score
from vault_lint.lint.verify import DEFAULT_THRESHOLD, judge_pair
from vault_lint.llm.embed_cache import EmbedCache
from vault_lint.llm.provider import Provider
from vault_lint.vault.repo import Vault


@dataclass(frozen=True)
class EvalMethodResult:
    method: str
    threshold: float
    metrics: Metrics
    llm_calls: int
    embed_misses: int
    errors: int
    recall_by_perturbation: dict[str, float]


@dataclass(frozen=True)
class EvalReport:
    date: str
    n_tune: int
    n_test: int
    results: tuple[EvalMethodResult, ...]


def _paragraph(vault: Vault, row: LabelRow) -> str:
    return vault.source_paragraphs(row.source_rel)[row.paragraph - 1].text


def _tune_threshold(vault: Vault, rows: list[LabelRow], cache: EmbedCache) -> float:
    if not rows:
        return DEFAULT_THRESHOLD
    scores = [judge_pair(r.text, [_paragraph(vault, r)], "embedding", 0.0, cache, None)[1] or 0.0 for r in rows]
    t, _ = best_threshold(scores, [r.label for r in rows])
    return t


def _recall_by_perturbation(rows: list[LabelRow], pred: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    kinds = sorted({r.perturbation for r in rows if r.perturbation})
    for k in kinds:
        idx = [i for i, r in enumerate(rows) if r.perturbation == k]
        hit = sum(1 for i in idx if pred[i] == "unsupported")
        out[k] = hit / len(idx) if idx else 0.0
    return out


def _evaluate(vault: Vault, rows: list[LabelRow], method: str, threshold: float,
              cache: EmbedCache | None, provider: Provider) -> EvalMethodResult:
    calls_before = len(provider.calls)
    misses_before = cache.misses if cache else 0
    pred: list[str] = []
    errors = 0
    for r in rows:
        try:
            kind, _, _ = judge_pair(r.text, [_paragraph(vault, r)], method, threshold, cache, provider)
        except (ValueError, RuntimeError, OSError):
            errors += 1
            kind = "supported"
        pred.append(kind)
    return EvalMethodResult(
        method=method, threshold=threshold, metrics=score(pred, [r.label for r in rows]),
        llm_calls=len(provider.calls) - calls_before,
        embed_misses=(cache.misses - misses_before) if cache else 0,
        errors=errors, recall_by_perturbation=_recall_by_perturbation(rows, pred),
    )


def render_eval_markdown(report: EvalReport) -> str:
    lines = [f"# Eval Report {report.date}", "", f"- tune: {report.n_tune} 件 / test: {report.n_test} 件", "",
             "| method | threshold | precision | recall | F1 | accuracy | LLM calls | errors |",
             "|---|---|---|---|---|---|---|---|"]
    for r in report.results:
        m = r.metrics
        lines.append(f"| {r.method} | {r.threshold:.2f} | {m.precision:.3f} | {m.recall:.3f} | {m.f1:.3f} | {m.accuracy:.3f} | {r.llm_calls} | {r.errors} |")
    lines += ["", "## 摂動種別ごとの再現率", ""]
    for r in report.results:
        parts = ", ".join(f"{k}={v:.2f}" for k, v in r.recall_by_perturbation.items()) or "-"
        lines.append(f"- {r.method}: {parts}")
    return "\n".join(lines) + "\n"


def run_eval(
    vault_root: Path, labels_path: Path, provider: Provider, methods: tuple[str, ...], seed: int,
    embed_cache_path: Path, out_dir: Path, date: str | None = None,
) -> EvalReport:
    vault = Vault(vault_root)
    rows = read_labels(labels_path)
    if not rows:
        raise ValueError(f"正解データが空です: {labels_path}")
    tune, test = split_rows(rows, seed)
    date = date or _date.today().isoformat()
    results: list[EvalMethodResult] = []
    needs_cache = any(m in ("embedding", "both") for m in methods)
    cache = EmbedCache(embed_cache_path, provider) if needs_cache else None
    try:
        threshold = _tune_threshold(vault, tune, cache) if cache else DEFAULT_THRESHOLD
        for method in methods:
            if method not in ("embedding", "llm", "both"):
                raise ValueError(f"未知の方式です: {method}")
            results.append(_evaluate(vault, test, method, threshold, cache if method != "llm" else None, provider))
    finally:
        if cache:
            cache.close()
    report = EvalReport(date=date, n_tune=len(tune), n_test=len(test), results=tuple(results))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"eval_{date}.md").write_text(render_eval_markdown(report), encoding="utf-8")
    payload = asdict(report)
    for r in payload["results"]:
        m = r.pop("metrics")
        r["metrics"] = {**m, "precision": Metrics(**m).precision, "recall": Metrics(**m).recall, "f1": Metrics(**m).f1, "accuracy": Metrics(**m).accuracy}
    (out_dir / f"eval_{date}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_eval_runner.py -q`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/eval/runner.py tests/test_eval_runner.py
git commit -m "feat: 評価の実行本体（分割・閾値調整・3方式の指標・報告）を追加"
```

---

### Task 8: CLI（`eval fetch / candidates / perturb / run`）

**Files:**
- Modify: `src/vault_lint/cli.py`, `README.md`
- Test: `tests/test_cli_eval.py`

**Interfaces:**
- `vault-lint eval fetch --category 機械学習 --limit 100 --out data/eval/vault [--date]` … `fetch_category`。出力: 取得件数
- `vault-lint eval candidates --vault DIR --out data/eval/labels.jsonl` … `extract_candidates` → 書き出し。件数を出力。既存ファイルがあれば `--force` が無い限り拒否
- `vault-lint eval perturb --vault DIR --labels FILE [--seed 1] [--ratio 1.0]` … 既存 labels を読み、perturbed 行を追加して上書き（既に perturbed 行があれば拒否）。件数を出力
- `vault-lint eval run --vault DIR --labels FILE [--methods embedding,llm,both] [--seed 1] [--provider gemini|fake] [--out reports] [--env-file]` … 結果表を標準出力にも出す
- README に eval の手順（fetch → compile/approve で要約を作る → candidates → perturb →（人手で human_checked を付ける）→ run）と、Wikipedia のライセンス表記を追記

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_cli_eval.py`:
```python
import json
import shutil
from pathlib import Path

from vault_lint import cli
from vault_lint.llm.provider import FakeProvider

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _vault(tmp_path: Path) -> Path:
    dst = tmp_path / "v"
    shutil.copytree(FIXTURE, dst)
    (dst / "10_sources" / "統計.md").write_text("---\ntype: source\n---\n# 統計\n\n平均は2000年に定義された。\n\n分散もある。\n", encoding="utf-8")
    (dst / "20_summaries" / "統計の要約.md").write_text("---\ntype: summary\n---\n# 統計の要約\n\n平均は2000年に定義された。[[10_sources/統計#p1]]\n", encoding="utf-8")
    return dst


def test_fetch_uses_injected_fetch(tmp_path: Path, monkeypatch, capsys):
    long_text = "本文。" * 300
    monkeypatch.setattr(cli, "urlopen_json", lambda params: (
        {"query": {"categorymembers": [{"title": "A"}]}} if params.get("list") == "categorymembers"
        else {"query": {"pages": [{"title": "A", "extract": long_text}]}}))
    code = cli.main(["eval", "fetch", "--category", "機械学習", "--limit", "1", "--out", str(tmp_path / "ev"), "--date", "2026-09-14"])
    assert code == 0 and "取得: 1" in capsys.readouterr().out
    assert (tmp_path / "ev" / "10_sources" / "A.md").exists()


def test_candidates_perturb_run_flow(tmp_path: Path, monkeypatch, capsys):
    vault = _vault(tmp_path)
    labels = tmp_path / "labels.jsonl"
    assert cli.main(["eval", "candidates", "--vault", str(vault), "--out", str(labels)]) == 0
    n = len(labels.read_text(encoding="utf-8").splitlines())
    assert n >= 1
    assert cli.main(["eval", "candidates", "--vault", str(vault), "--out", str(labels)]) == 2  # 既存を拒否
    assert cli.main(["eval", "perturb", "--vault", str(vault), "--labels", str(labels), "--seed", "1"]) == 0
    assert len(labels.read_text(encoding="utf-8").splitlines()) > n
    assert cli.main(["eval", "perturb", "--vault", str(vault), "--labels", str(labels)]) == 2  # 二重摂動を拒否
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[{"verdict": "no", "reason": ""}] * 100, dim=4))
    code = cli.main(["eval", "run", "--vault", str(vault), "--labels", str(labels), "--methods", "llm",
                     "--provider", "fake", "--out", str(tmp_path / "out"), "--date", "2026-09-14"])
    out = capsys.readouterr().out
    assert code == 0 and "| llm |" in out
    assert (tmp_path / "out" / "eval_2026-09-14.json").exists()
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_cli_eval.py -q`
Expected: FAIL

- [ ] **Step 3: 実装**

`cli.py` に `eval` サブコマンド群を追加する。`from vault_lint.eval.wikipedia import fetch_category, urlopen_json` のように module 名で import して、テストが `cli.urlopen_json` を差し替えられるようにする（`fetch_category(..., fetch=urlopen_json)` を呼ぶときは `fetch=cli.urlopen_json` ではなく、`_cmd_eval_fetch` の中で `fetch=urlopen_json` と書けば monkeypatch が効く。module グローバルを関数実行時に参照するため）。

```python
def _cmd_eval_fetch(args) -> int:
    written = fetch_category(args.category, args.limit, args.out, args.date or _date.today().isoformat(), fetch=urlopen_json)
    print(f"取得: {len(written)}")
    return 0


def _cmd_eval_candidates(args) -> int:
    if args.out.exists() and not args.force:
        raise FileExistsError(f"既に存在します（--force で上書き）: {args.out}")
    rows = extract_candidates(Vault(args.vault))
    write_labels(args.out, rows)
    print(f"候補: {len(rows)}")
    return 0


def _cmd_eval_perturb(args) -> int:
    rows = read_labels(args.labels)
    if any(r.origin == "perturbed" for r in rows):
        raise ValueError("既に摂動済みの行があります")
    added = perturb(rows, Vault(args.vault), seed=args.seed, ratio=args.ratio)
    write_labels(args.labels, rows + added)
    print(f"摂動: {len(added)}")
    return 0


def _cmd_eval_run(args) -> int:
    _load_env(args.env_file)
    provider = get_provider(args.provider)
    methods = tuple(m.strip() for m in args.methods.split(",") if m.strip())
    rep = run_eval(args.vault, args.labels, provider, methods, seed=args.seed,
                   embed_cache_path=args.out / "embed_cache.sqlite", out_dir=args.out, date=args.date)
    print(render_eval_markdown(rep))
    return 0
```
引数は Interfaces の通り。`_COMMANDS` に `"eval"` を足し、`eval` の下位コマンドは `args.eval_command` で分岐する。`main` の except に `FileExistsError` が入っていることを確認。

README に「評価」の節を追加（手順、ライセンス表記「本リポジトリの `data/eval/` に含まれる Wikipedia 由来の資料は CC BY-SA 4.0 です。各ファイルの frontmatter に出典 URL があります」）。

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest -q`
Expected: 全件 passed、ゲート通過

- [ ] **Step 5: Commit**

```bash
git add src tests README.md
git commit -m "feat: CLI に eval fetch / candidates / perturb / run を追加"
```

---

### Task 9: 評価データの作成と実行（Gemini の鍵が必要）

**Files:**
- Create: `data/eval/vault/10_sources/*.md`（Wikipedia）、`data/eval/vault/20_summaries/*.md` ほか（compile + approve の成果）、`data/eval/labels.jsonl`、`reports/eval_<date>.md`（README に転記）
- Modify: `README.md`（評価結果）

手順（すべてリポジトリ直下で実行。鍵の値は表示しない）:

- [ ] **Step 1: 取得** `vault-lint eval fetch --category 機械学習 --limit 100 --out data/eval/vault`。`data/eval/vault/90_system/` に `index.md`（`# Index\n\n## Sources\n\nまだありません。\n\n## Concepts\n\nまだありません。\n\n## Entities\n\nまだありません。\n`）と `log.md`（`# Log\n`）を置く
- [ ] **Step 2: 要約を作る** `vault-lint compile --vault data/eval/vault --proposals data/eval/proposals --state data/eval/state.json`（100 本で数十分。レート制限に当たったら `--only` で分けて回す）。生成された提案を `vault-lint proposals --proposals data/eval/proposals` で一覧し、内容を数件目視してから、全部 `approve`（`for` ループでよい）。approve 後に `vault-lint lint --vault data/eval/vault` で `uncited` と `broken_citation` が 0 であることを確認する
- [ ] **Step 3: 候補と摂動** `vault-lint eval candidates --vault data/eval/vault --out data/eval/labels.jsonl` → `vault-lint eval perturb --vault data/eval/vault --labels data/eval/labels.jsonl --seed 1`。目標は original 300 文以上
- [ ] **Step 4: 人手確認** original 行から 50 件、perturbed 行から 50 件（合計100件）を無作為に読み、根拠段落と照らして誤りがあれば `label` を直し、見た行は `human_checked: true` にする。この件数と直した件数を README に書く
- [ ] **Step 5: 実行** `vault-lint eval run --vault data/eval/vault --labels data/eval/labels.jsonl --methods embedding,llm,both --seed 1 --out reports`。表を README の「評価結果」に転記し、`data/eval/` をコミットする（`proposals/` と `state.json` はコミットしない。`.gitignore` に `data/eval/proposals/` と `data/eval/state.json` を足す）
- [ ] **Step 6: Commit** `git add data/eval README.md .gitignore && git commit -m "data: Wikipedia 機械学習分野の評価データと評価結果を追加"`

---

## 段階3の完了条件

- `vault-lint lint --verify both` が FakeProvider で通り、報告に `supported` / `unsupported` と照合統計が出る
- `vault-lint eval run` が FakeProvider で3方式の表を出す
- 全テスト成功、カバレッジ 80% 以上
- （鍵が用意でき次第）Wikipedia 100 本の評価データで3方式の precision / recall / F1 が README に載っている
