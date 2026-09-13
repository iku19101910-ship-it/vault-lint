# vault-lint 段階4 実装計画（Streamlit 画面）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ブラウザで「健全性の推移」「警告一覧（該当文と出典段落を並べて表示）」「提案の承認・却下」「評価結果」を見られる Streamlit 画面を追加し、`vault-lint ui` で起動できるようにする。

**Architecture:** 画面のデータ加工は `src/vault_lint/ui/data.py` に純粋関数として置き、単体テストする。Streamlit 本体 `src/vault_lint/ui/app.py` は薄く保ち、`streamlit.testing.v1.AppTest` の煙テストだけ行う（カバレッジからは除外）。承認・却下は段階2の `apply.approve` / `apply.reject` をそのまま呼ぶ。

**Tech Stack:** streamlit（任意依存 `ui`）、pandas（streamlit に同梱）

**Spec:** `docs/superpowers/specs/2026-09-14-vault-lint-design.md` §4.7

## Global Constraints

- Python 3.13、`.venv`、テストは `.venv/Scripts/python -m pytest -q`（ゲート 80%）。`GOOGLE_API_KEY` が export されているので、キー無し前提のテストは両方 delenv
- streamlit は `[project.optional-dependencies] ui = ["streamlit>=1.40"]`。未インストール時、`vault-lint ui` は `ConfigError("streamlit がインストールされていません（pip install 'vault-lint[ui]'）")` で exit 2
- 画面の設定はサイドバーで入力し、既定値は環境変数 `VAULT_LINT_VAULT` / `VAULT_LINT_REPORTS`（既定 `reports`）/ `VAULT_LINT_PROPOSALS`（既定 `proposals`）/ `VAULT_LINT_STATE`（既定 `reports/state.json`）/ `VAULT_LINT_DECISIONS`（既定 `reports/decisions.jsonl`）
- 画面は読み取りが基本。書き込みは承認・却下ボタンだけで、どちらも `apply.approve` / `apply.reject` 経由
- `src/vault_lint/ui/app.py` は `[tool.coverage.run] omit` に加える
- コミットメッセージは `<type>: <説明>`

---

## ファイル構成（追加分）

```
src/vault_lint/ui/
  __init__.py
  data.py        報告 JSON / 評価 JSON / 提案の読み込みと整形（純粋関数）
  app.py         Streamlit 本体
src/vault_lint/cli.py   ui サブコマンド（変更）
tests/test_ui_data.py
tests/test_ui_app.py    AppTest の煙テスト（streamlit 無ければ skip）
tests/fixtures/reports/lint_2026-09-13.json, lint_2026-09-14.json, eval_2026-09-14.json
```

---

### Task 1: データ層（`ui/data.py`）

**Files:**
- Create: `src/vault_lint/ui/__init__.py`, `src/vault_lint/ui/data.py`, `tests/fixtures/reports/*.json`
- Test: `tests/test_ui_data.py`

**Interfaces:**
- `load_lint_reports(reports_dir: Path) -> list[dict]` … `lint_*.json` を日付順に。壊れた JSON は飛ばして `errors` に記録するため、戻り値は `(reports, errors)` ではなく、`LoadResult(reports: list[dict], errors: list[str])`
- `trend_table(reports: list[dict], kinds: tuple[str, ...]) -> list[dict]` … `[{"date": ..., kind: count, ...}]`（欠けている kind は 0）
- `latest(reports) -> dict | None`
- `filter_findings(report: dict, kinds: set[str] | None, note_contains: str) -> list[dict]` … kind と note_rel 部分一致で絞る。`line_no` 昇順、`note_rel` 順
- `paragraph_text(vault: Vault, source_rel: str, paragraph: int) -> str` … 無ければ `"（段落を読めません: 理由）"`
- `load_eval_reports(reports_dir) -> LoadResult` … `eval_*.json`
- `proposal_view(proposals_dir: Path, proposal: Proposal) -> list[dict]` … ページごとに `{"target_rel", "kind", "is_append", "content"}`（`load_rendered` を使う）

- [ ] **Step 1: fixture と失敗するテスト**

`tests/fixtures/reports/lint_2026-09-13.json`:
```json
{"schema": 1, "vault": "x", "date": "2026-09-13", "counts": {"uncited": 3, "cited": 1},
 "findings": [
  {"kind": "uncited", "note_rel": "20_summaries/a.md", "line_no": 8, "text": "文A。", "detail": "", "score": null, "citations": []},
  {"kind": "cited", "note_rel": "20_summaries/a.md", "line_no": 7, "text": "文B。", "detail": "10_sources/s.md#p1", "score": null,
   "citations": [{"source_rel": "10_sources/s.md", "paragraph": 1, "raw": "[[10_sources/s#p1]]"}]}
 ]}
```
`tests/fixtures/reports/lint_2026-09-14.json`:
```json
{"schema": 1, "vault": "x", "date": "2026-09-14", "counts": {"uncited": 1, "unsupported": 2, "supported": 4},
 "verify": {"method": "both", "threshold": 0.75, "checked": 6, "llm_calls": 2, "embed_misses": 6, "errors": 0},
 "findings": [
  {"kind": "unsupported", "note_rel": "20_summaries/b.md", "line_no": 9, "text": "文C。", "detail": "llm: no — 段落にない", "score": 0.61,
   "citations": [{"source_rel": "10_sources/s.md", "paragraph": 2, "raw": "[[10_sources/s#p2]]"}]},
  {"kind": "uncited", "note_rel": "20_summaries/a.md", "line_no": 8, "text": "文A。", "detail": "", "score": null, "citations": []}
 ]}
```
`tests/fixtures/reports/eval_2026-09-14.json`:
```json
{"date": "2026-09-14", "n_tune": 10, "n_test": 10,
 "results": [{"method": "embedding", "threshold": 0.7, "metrics": {"tp": 4, "fp": 1, "fn": 1, "tn": 4, "precision": 0.8, "recall": 0.8, "f1": 0.8, "accuracy": 0.8},
              "llm_calls": 0, "embed_misses": 20, "errors": 0, "recall_by_perturbation": {"shift_paragraph": 1.0}}]}
```

`tests/test_ui_data.py`:
```python
from pathlib import Path

from vault_lint.ui.data import (
    filter_findings, latest, load_eval_reports, load_lint_reports, paragraph_text, proposal_view, trend_table,
)
from vault_lint.vault.repo import Vault

REPORTS = Path(__file__).parent / "fixtures" / "reports"
VAULT = Path(__file__).parent / "fixtures" / "vault"


def test_load_lint_reports_sorted_and_skips_broken(tmp_path: Path):
    import shutil
    shutil.copytree(REPORTS, tmp_path / "r")
    (tmp_path / "r" / "lint_2026-09-15.json").write_text("{broken", encoding="utf-8")
    res = load_lint_reports(tmp_path / "r")
    assert [r["date"] for r in res.reports] == ["2026-09-13", "2026-09-14"]
    assert len(res.errors) == 1 and "lint_2026-09-15.json" in res.errors[0]


def test_trend_table_fills_missing_kinds():
    rows = trend_table(load_lint_reports(REPORTS).reports, ("uncited", "unsupported"))
    assert rows == [{"date": "2026-09-13", "uncited": 3, "unsupported": 0},
                    {"date": "2026-09-14", "uncited": 1, "unsupported": 2}]


def test_latest_and_filter():
    reports = load_lint_reports(REPORTS).reports
    rep = latest(reports)
    assert rep["date"] == "2026-09-14"
    assert [f["kind"] for f in filter_findings(rep, {"unsupported"}, "")] == ["unsupported"]
    assert filter_findings(rep, None, "a.md")[0]["note_rel"] == "20_summaries/a.md"
    assert latest([]) is None


def test_paragraph_text_ok_and_missing():
    v = Vault(VAULT)
    assert paragraph_text(v, "10_sources/機械学習.md", 2).startswith("教師あり学習では")
    assert "読めません" in paragraph_text(v, "10_sources/ない.md", 1)
    assert "読めません" in paragraph_text(v, "10_sources/機械学習.md", 9)


def test_load_eval_reports():
    res = load_eval_reports(REPORTS)
    assert len(res.reports) == 1 and res.reports[0]["results"][0]["method"] == "embedding"


def test_proposal_view(tmp_path: Path):
    from vault_lint.compile.proposals import write_proposal
    from vault_lint.compile.types import CitedSentence, PageDraft, Proposal
    p = Proposal("20260914-120000_s", "10_sources/s.md", "h", "2026-09-14",
                 (PageDraft("summary", "S", (), "line", (CitedSentence("文。", (1,)),), "20_summaries/s.md", False),))
    write_proposal(tmp_path, p, {"20_summaries/s.md": "# S\n"})
    view = proposal_view(tmp_path, p)
    assert view == [{"target_rel": "20_summaries/s.md", "kind": "summary", "is_append": False, "content": "# S\n"}]
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_ui_data.py -q`
Expected: FAIL

- [ ] **Step 3: 実装**

`src/vault_lint/ui/__init__.py` は空。

`src/vault_lint/ui/data.py`:
```python
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from vault_lint.compile.proposals import load_rendered
from vault_lint.compile.types import Proposal
from vault_lint.vault.repo import Vault


@dataclass
class LoadResult:
    reports: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _load_glob(reports_dir: Path, pattern: str) -> LoadResult:
    res = LoadResult()
    root = Path(reports_dir)
    if not root.is_dir():
        return res
    for path in sorted(root.glob(pattern)):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "date" not in data:
                raise ValueError("date がありません")
            res.reports.append(data)
        except (ValueError, OSError) as e:
            res.errors.append(f"{path.name}: {e}")
    res.reports.sort(key=lambda r: r["date"])
    return res


def load_lint_reports(reports_dir: Path) -> LoadResult:
    return _load_glob(reports_dir, "lint_*.json")


def load_eval_reports(reports_dir: Path) -> LoadResult:
    return _load_glob(reports_dir, "eval_*.json")


def trend_table(reports: list[dict], kinds: tuple[str, ...]) -> list[dict]:
    return [{"date": r["date"], **{k: int(r.get("counts", {}).get(k, 0)) for k in kinds}} for r in reports]


def latest(reports: list[dict]) -> dict | None:
    return reports[-1] if reports else None


def filter_findings(report: dict, kinds: set[str] | None, note_contains: str) -> list[dict]:
    rows = [
        f for f in report.get("findings", [])
        if (kinds is None or f.get("kind") in kinds) and (note_contains in f.get("note_rel", ""))
    ]
    return sorted(rows, key=lambda f: (f.get("note_rel", ""), int(f.get("line_no", 0))))


def paragraph_text(vault: Vault, source_rel: str, paragraph: int) -> str:
    try:
        paragraphs = vault.source_paragraphs(source_rel)
        return paragraphs[paragraph - 1].text
    except (FileNotFoundError, ValueError, IndexError) as e:
        return f"（段落を読めません: {e or '段落番号が範囲外'}）"


def proposal_view(proposals_dir: Path, proposal: Proposal) -> list[dict]:
    rendered = load_rendered(proposals_dir, proposal)
    return [
        {"target_rel": p.target_rel, "kind": p.kind, "is_append": p.is_append, "content": rendered[p.target_rel]}
        for p in proposal.pages
    ]
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_ui_data.py -q`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/ui tests/test_ui_data.py tests/fixtures/reports
git commit -m "feat: 画面用のデータ整形関数を追加"
```

---

### Task 2: Streamlit 本体と煙テスト

**Files:**
- Create: `src/vault_lint/ui/app.py`
- Modify: `pyproject.toml`（`ui` extra、coverage omit）
- Test: `tests/test_ui_app.py`

**Interfaces:**
- `app.py` はスクリプトとして `streamlit run` される。設定はサイドバー（`st.text_input`）、既定値は環境変数（Global Constraints）
- タブ: 「推移」「警告」「提案」「評価」
  - 推移: `trend_table(reports, ("uncited", "unsupported", "broken_citation", "verify_error"))` を `st.line_chart`（date を index に）
  - 警告: 最新報告の kind を `st.multiselect`（既定は失敗種別）、note の部分一致 `st.text_input`。各行を `st.expander(f"{note_rel}:{line_no} — {text}")` で開くと detail と、citations があれば出典段落本文を `st.code` で並べる。`verify` があれば照合統計を `st.caption`
  - 提案: `list_proposals(dir)` を一覧。各提案を expander で開くと `proposal_view` の内容を `st.code(language="markdown")`。「承認」ボタンで `approve(...)`、理由入力＋「却下」ボタンで `reject(...)`。結果は `st.success` / `st.error`（例外メッセージ）。処理後 `st.rerun()`
  - 評価: `load_eval_reports` の最新の `results` を `st.dataframe`
- 読み込みエラー（`LoadResult.errors`）は `st.warning` で列挙

- [ ] **Step 1: 失敗するテスト**

`tests/test_ui_app.py`:
```python
import shutil
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")

APP = Path(__file__).parents[1] / "src" / "vault_lint" / "ui" / "app.py"
REPORTS = Path(__file__).parent / "fixtures" / "reports"
VAULT = Path(__file__).parent / "fixtures" / "vault"


def _run(tmp_path: Path, monkeypatch):
    vault = tmp_path / "vault"
    shutil.copytree(VAULT, vault)
    reports = tmp_path / "reports"
    shutil.copytree(REPORTS, reports)
    monkeypatch.setenv("VAULT_LINT_VAULT", str(vault))
    monkeypatch.setenv("VAULT_LINT_REPORTS", str(reports))
    monkeypatch.setenv("VAULT_LINT_PROPOSALS", str(tmp_path / "proposals"))
    at = st_testing.AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    return at


def test_app_renders_without_exception(tmp_path: Path, monkeypatch):
    at = _run(tmp_path, monkeypatch)
    assert not at.exception
    texts = " ".join(t.value for t in at.markdown) + " ".join(c.value for c in at.caption)
    assert "2026-09-14" in texts or any("2026-09-14" in str(x) for x in at.get("expander"))


def test_app_shows_proposals_list(tmp_path: Path, monkeypatch):
    from vault_lint.compile.proposals import write_proposal
    from vault_lint.compile.types import CitedSentence, PageDraft, Proposal
    p = Proposal("20260914-120000_s", "10_sources/機械学習.md", "h", "2026-09-14",
                 (PageDraft("summary", "S", (), "line", (CitedSentence("文。", (1,)),), "20_summaries/s.md", False),))
    write_proposal(tmp_path / "proposals", p, {"20_summaries/s.md": "# S\n"})
    at = _run(tmp_path, monkeypatch)
    assert not at.exception
    assert any("20260914-120000_s" in e.label for e in at.expander)
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pip install -e ".[dev,ui]"` の後 `.venv/Scripts/python -m pytest tests/test_ui_app.py -q`
Expected: FAIL（app.py が無い）

- [ ] **Step 3: 実装**

`pyproject.toml`: `ui = ["streamlit>=1.40"]` を optional-dependencies に追加。`[tool.coverage.run] omit` に `"*/ui/app.py"` を追加。

`src/vault_lint/ui/app.py`:
```python
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from vault_lint.compile.apply import approve, reject
from vault_lint.compile.proposals import list_proposals
from vault_lint.ui.data import (
    filter_findings, latest, load_eval_reports, load_lint_reports, paragraph_text, proposal_view, trend_table,
)
from vault_lint.vault.repo import Vault

FAIL_KINDS = ("uncited", "unsupported", "broken_citation", "broken_link", "ambiguous_link", "verify_error", "parse_error")
TREND_KINDS = ("uncited", "unsupported", "broken_citation", "verify_error")

st.set_page_config(page_title="vault-lint", layout="wide")
st.title("vault-lint")

with st.sidebar:
    st.header("設定")
    vault_dir = Path(st.text_input("vault", os.environ.get("VAULT_LINT_VAULT", "")))
    reports_dir = Path(st.text_input("reports", os.environ.get("VAULT_LINT_REPORTS", "reports")))
    proposals_dir = Path(st.text_input("proposals", os.environ.get("VAULT_LINT_PROPOSALS", "proposals")))
    state_path = Path(st.text_input("state", os.environ.get("VAULT_LINT_STATE", "reports/state.json")))
    decisions_path = Path(st.text_input("decisions", os.environ.get("VAULT_LINT_DECISIONS", "reports/decisions.jsonl")))

lint_res = load_lint_reports(reports_dir)
for err in lint_res.errors:
    st.warning(f"読み込めない報告: {err}")
vault = Vault(vault_dir) if vault_dir.is_dir() else None
if vault is None:
    st.warning("vault のパスが正しくありません")

tab_trend, tab_findings, tab_proposals, tab_eval = st.tabs(["推移", "警告", "提案", "評価"])

with tab_trend:
    rows = trend_table(lint_res.reports, TREND_KINDS)
    if rows:
        st.line_chart(pd.DataFrame(rows).set_index("date"))
    else:
        st.info("lint の報告がまだありません")

with tab_findings:
    rep = latest(lint_res.reports)
    if rep is None:
        st.info("lint の報告がまだありません")
    else:
        st.markdown(f"最新の報告: **{rep['date']}**")
        if "verify" in rep:
            v = rep["verify"]
            st.caption(f"照合: method={v.get('method')} checked={v.get('checked')} llm_calls={v.get('llm_calls')} errors={v.get('errors')}")
        all_kinds = sorted(rep.get("counts", {}).keys())
        kinds = st.multiselect("種別", all_kinds, default=[k for k in all_kinds if k in FAIL_KINDS])
        note_q = st.text_input("ノート名で絞る", "")
        for f in filter_findings(rep, set(kinds), note_q):
            where = f"{f['note_rel']}:{f['line_no']}" if f.get("line_no") else f["note_rel"]
            with st.expander(f"[{f['kind']}] {where} — {f['text']}"):
                if f.get("detail"):
                    st.write(f["detail"])
                if f.get("score") is not None:
                    st.write(f"score: {f['score']:.2f}")
                for c in f.get("citations", []):
                    st.markdown(f"出典 `{c['source_rel']}#p{c['paragraph']}`")
                    if vault is not None:
                        st.code(paragraph_text(vault, c["source_rel"], int(c["paragraph"])), language="markdown")

with tab_proposals:
    pending = list_proposals(proposals_dir)
    if not pending:
        st.info("保留中の提案はありません")
    for p in pending:
        with st.expander(f"{p.id} — {p.source_rel}（{len(p.pages)} ページ）"):
            for page in proposal_view(proposals_dir, p):
                st.markdown(f"**{page['target_rel']}** {'（追記）' if page['is_append'] else '（新規）'}")
                st.code(page["content"], language="markdown")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("承認", key=f"approve-{p.id}"):
                    try:
                        written = approve(vault_dir, proposals_dir, p.id, state_path, decisions_path)
                        st.success("書き込み: " + ", ".join(written))
                        st.rerun()
                    except Exception as e:  # 画面には理由を見せる
                        st.error(f"承認できませんでした: {e}")
            with col2:
                reason = st.text_input("却下理由", key=f"reason-{p.id}")
                if st.button("却下", key=f"reject-{p.id}"):
                    try:
                        reject(proposals_dir, p.id, decisions_path, reason or "理由なし")
                        st.success("却下しました")
                        st.rerun()
                    except Exception as e:
                        st.error(f"却下できませんでした: {e}")

with tab_eval:
    ev = load_eval_reports(reports_dir)
    for err in ev.errors:
        st.warning(f"読み込めない評価: {err}")
    rep = latest(ev.reports)
    if rep is None:
        st.info("評価の報告がまだありません")
    else:
        st.markdown(f"最新の評価: **{rep['date']}**（tune {rep.get('n_tune')} / test {rep.get('n_test')}）")
        table = [
            {"method": r["method"], "threshold": r["threshold"], **{k: r["metrics"].get(k) for k in ("precision", "recall", "f1", "accuracy")},
             "llm_calls": r.get("llm_calls"), "errors": r.get("errors")}
            for r in rep.get("results", [])
        ]
        st.dataframe(pd.DataFrame(table))
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_ui_app.py tests/test_ui_data.py -q` → passed。続けて全体 `.venv/Scripts/python -m pytest -q`

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src/vault_lint/ui/app.py tests/test_ui_app.py
git commit -m "feat: Streamlit 画面（推移・警告・提案・評価）を追加"
```

---

### Task 3: `vault-lint ui` と README

**Files:**
- Modify: `src/vault_lint/cli.py`, `README.md`
- Test: `tests/test_cli_ui.py`

**Interfaces:**
- `vault-lint ui --vault PATH [--reports DIR] [--proposals DIR] [--state FILE] [--decisions FILE] [--port 8501]` … 環境変数 `VAULT_LINT_*` を設定して `subprocess.run([sys.executable, "-m", "streamlit", "run", <app.py の絶対パス>, "--server.port", str(port)])` を呼ぶ。終了コードはそのまま返す。`streamlit` を import できなければ `ConfigError`
- テストは `subprocess.run` を monkeypatch して引数と環境を検証する

- [ ] **Step 1: 失敗するテスト**

`tests/test_cli_ui.py`:
```python
import sys
from pathlib import Path

from vault_lint import cli


def test_ui_launches_streamlit_with_env(tmp_path: Path, monkeypatch):
    seen = {}

    def fake_run(args, env=None, **kw):
        seen["args"] = args
        seen["env"] = env
        class R: returncode = 0
        return R()

    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    monkeypatch.setattr(cli, "_streamlit_available", lambda: True)
    code = cli.main(["ui", "--vault", str(tmp_path), "--port", "8600"])
    assert code == 0
    assert seen["args"][:3] == [sys.executable, "-m", "streamlit"] and "run" in seen["args"]
    assert seen["args"][-2:] == ["--server.port", "8600"]
    assert seen["env"]["VAULT_LINT_VAULT"] == str(tmp_path)
    assert seen["args"][4].endswith("app.py")


def test_ui_without_streamlit_exits_2(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_streamlit_available", lambda: False)
    assert cli.main(["ui", "--vault", str(tmp_path)]) == 2
    assert "streamlit" in capsys.readouterr().err
```

- [ ] **Step 2: 失敗を確認** → FAIL

- [ ] **Step 3: 実装**

`cli.py` に追加:
```python
import importlib.util
import os
import subprocess


def _streamlit_available() -> bool:
    return importlib.util.find_spec("streamlit") is not None


def _cmd_ui(args: argparse.Namespace) -> int:
    if not _streamlit_available():
        raise ConfigError("streamlit がインストールされていません（pip install 'vault-lint[ui]'）")
    app = Path(__file__).resolve().parent / "ui" / "app.py"
    env = {
        **os.environ,
        "VAULT_LINT_VAULT": str(args.vault),
        "VAULT_LINT_REPORTS": str(args.reports),
        "VAULT_LINT_PROPOSALS": str(args.proposals),
        "VAULT_LINT_STATE": str(args.state),
        "VAULT_LINT_DECISIONS": str(args.decisions),
    }
    cmd = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(args.port)]
    return subprocess.run(cmd, env=env).returncode
```
`ui` サブコマンドの引数は Interfaces の通り（既定は他コマンドと同じ定数）。`_COMMANDS["ui"] = _cmd_ui`。

README に「画面」の節（`pip install -e ".[ui]"`、`vault-lint ui --vault <path>`、4つのタブの説明、承認・却下は画面からもできること）。

- [ ] **Step 4: 成功を確認** → 全体 `.venv/Scripts/python -m pytest -q`

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/cli.py tests/test_cli_ui.py README.md
git commit -m "feat: vault-lint ui で Streamlit 画面を起動できるようにする"
```

---

## 段階4の完了条件

- `vault-lint ui --vault <path>` で画面が開き、4タブが表示される（手動確認: Browser で `http://localhost:8501` を開き、警告タブで出典段落が並ぶこと、提案タブで承認ボタンが動くことを確認してスクリーンショットを README に載せる）
- AppTest の煙テストが通る。全テスト成功、カバレッジ 80% 以上（app.py は除外）
