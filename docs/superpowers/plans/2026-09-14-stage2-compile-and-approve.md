# vault-lint 段階2 実装計画（compile と承認フロー）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `10_sources` の新規・変更資料を LLM で要約・人物・概念ページの「提案」に変換し、人が承認したものだけを vault に書き込み、index と log と承認記録を更新できる状態にする。

**Architecture:** `src/vault_lint/compile/` に、状態（資料ハッシュ）、プロンプトと応答の検証、Markdown の描画、提案ディレクトリの読み書き、承認・却下の適用、実行本体を置く。LLM は段階1の `Provider` 窓口経由で呼び、テストは `FakeProvider` で行う。vault への書き込みは承認時だけで、必ず `Vault.write_note` を通す。

**Tech Stack:** Python 3.13、pytest、pyyaml、python-dotenv（`.env` 読み込み）、google-genai（任意依存）

**Spec:** `docs/superpowers/specs/2026-09-14-vault-lint-design.md`（§4.3 compile、§4.6 承認フロー、§5 エラー処理）

## Global Constraints

- Python 3.13、仮想環境 `.venv`、テストは `.venv/Scripts/python -m pytest -q`（カバレッジゲート 80% が有効）
- `10_sources` は読み取り専用。書き込みは `Vault.write_note` のみ経由（直接 `write_text` しない）
- 出典印の形式は `[[10_sources/<資料stem>#p<N>]]`。N は `split_paragraphs` の番号（見出しのみの塊は飛ばす、フェンスは1塊）
- 提案は `proposals/<ID>/` に置き、承認されるまで vault には書かない。ID は `YYYYMMDD-HHMMSS_<資料stem>`
- 承認時は、提案作成時に記録した対象ファイルのハッシュと現在のハッシュが一致することを確認し、違えば中断する
- 承認・却下の記録は `reports/decisions.jsonl` に1行1件（JSON）
- LLM 応答は JSON スキーマで検証し、不正なら1回だけ再試行、それでも駄目ならその資料を飛ばして報告に残す。黙って空にしない
- API キーは環境変数 `GEMINI_API_KEY`、無ければ `GOOGLE_API_KEY`。CLI はカレントディレクトリの `.env` があれば読む（`--env-file` で別パス指定可）
- frontmatter は vault の schema（type / status / created / updated / sources / tags、必要なら aliases）に従う
- コミットメッセージは `<type>: <説明>`

---

## ファイル構成（追加分）

```
src/vault_lint/
  compile/
    __init__.py
    types.py        CitedSentence, PageDraft, Proposal
    state.py        reports/state.json（資料ハッシュ）の読み書きと差分検出
    prompt.py       JSON スキーマ、プロンプト組み立て
    parse.py        LLM 応答 dict → Proposal（検証込み）
    render.py       PageDraft → Markdown（新規ページ、追記断片）
    proposals.py    提案ディレクトリの書き出し・一覧・読み込み・状態更新
    apply.py        承認・却下（vault 書き込み、index/log/state/decisions 更新）
    runner.py       run_compile
  cli.py            compile / proposals / approve / reject を追加
tests/
  test_lines_fence.py, test_compile_state.py, test_compile_prompt.py, test_compile_parse.py,
  test_compile_render.py, test_compile_proposals.py, test_compile_runner.py, test_compile_apply.py,
  test_cli_compile.py
```

---

### Task 1: 段階1の残課題3件（フェンス奇数、cli の reconfigure、write_note のキャッシュ無効化）

**Files:**
- Modify: `src/vault_lint/vault/lines.py`, `src/vault_lint/vault/repo.py`, `src/vault_lint/lint/citations.py`, `src/vault_lint/cli.py`
- Test: `tests/test_lines_fence.py`（新規）、`tests/test_repo.py`（追記）、`tests/test_lint_citations.py`（追記）

**Interfaces:**
- Produces: `lines.assert_fences_closed(body: str) -> None`（奇数個なら `ValueError("コードフェンスが閉じていません")`）。`Vault.read_note` と `Vault.source_paragraphs` がこれを呼ぶ。`Vault.write_note` は書き込み後に `refresh()` を呼ぶ

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_lines_fence.py`:
```python
import pytest

from vault_lint.vault.lines import assert_fences_closed


def test_even_fences_pass():
    assert_fences_closed("a\n```\ncode\n```\nb\n")
    assert_fences_closed("no fences\n")


def test_odd_fences_raise():
    with pytest.raises(ValueError, match="閉じていません"):
        assert_fences_closed("a\n```\ncode\n")
```

`tests/test_repo.py` に追記:
```python
def test_read_note_with_unterminated_fence_raises(tmp_path: Path):
    (tmp_path / "20_summaries").mkdir()
    (tmp_path / "20_summaries" / "a.md").write_text("x\n```\ny\n", encoding="utf-8")
    with pytest.raises(ValueError, match="閉じていません"):
        Vault(tmp_path).read_note("20_summaries/a.md")


def test_write_note_invalidates_caches(tmp_path: Path):
    v = Vault(tmp_path)
    assert v.iter_rels(folders=None) == []
    v.write_note("20_summaries/new.md", "text\n")
    assert v.iter_rels(folders=None) == ["20_summaries/new.md"]
```

`tests/test_lint_citations.py` に追記:
```python
def test_source_with_unterminated_fence_is_broken_citation(tmp_path: Path):
    (tmp_path / "10_sources").mkdir()
    (tmp_path / "20_summaries").mkdir()
    (tmp_path / "10_sources" / "s.md").write_text("p\n```\ncode\n", encoding="utf-8")
    (tmp_path / "20_summaries" / "a.md").write_text("文。[[10_sources/s#p1]]\n", encoding="utf-8")
    v = Vault(tmp_path)
    f = classify_citations(v, v.read_note("20_summaries/a.md"))
    assert f[0].kind == "broken_citation"
    assert "閉じていません" in f[0].detail
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_lines_fence.py tests/test_repo.py tests/test_lint_citations.py -q`
Expected: 新規テストが FAIL

- [ ] **Step 3: 実装**

`src/vault_lint/vault/lines.py` に追加:
```python
def count_fences(body: str) -> int:
    return sum(1 for line in body.split("\n") if line.strip().startswith("```"))


def assert_fences_closed(body: str) -> None:
    """コードフェンス（```）が奇数個なら ValueError。段落番号と文分割の安定性を守るため。"""
    if count_fences(body) % 2 == 1:
        raise ValueError("コードフェンスが閉じていません")
```

`src/vault_lint/vault/repo.py`:
- import に `from vault_lint.vault.lines import assert_fences_closed` を追加
- `read_note` で `fm, body, offset = split_frontmatter(text)` の直後に `assert_fences_closed(body)` を追加
- `source_paragraphs` でファイルを読んだ直後（`split_paragraphs` の前）に `assert_fences_closed(text)` を追加
- `write_note` の最後に `self.refresh()` を追加

`src/vault_lint/lint/citations.py` の `_check_citation`:
```python
    try:
        paragraphs = vault.source_paragraphs(source_rel)
    except FileNotFoundError:
        return f"資料が存在しません: {source_rel}"
    except ValueError as e:
        return f"資料を解析できません: {source_rel}（{e}）"
```

`src/vault_lint/cli.py` の `main`: `reconfigure` の2つの `if` を `try:` の内側（`args = ...` の前）に移す。

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest -q`
Expected: 全件 passed（66件前後）

- [ ] **Step 5: Commit**

```bash
git add src tests
git commit -m "fix: 閉じていないフェンスを parse_error にし、write_note でキャッシュを無効化し、reconfigure を try 内に移す"
```

---

### Task 2: compile の型と状態（資料ハッシュ）

**Files:**
- Create: `src/vault_lint/compile/__init__.py`, `src/vault_lint/compile/types.py`, `src/vault_lint/compile/state.py`
- Test: `tests/test_compile_state.py`

**Interfaces:**
- Produces（types.py）:
  - `CitedSentence(text: str, paragraphs: tuple[int, ...])`
  - `PageDraft(kind: str, title: str, aliases: tuple[str, ...], summary_line: str, sentences: tuple[CitedSentence, ...], target_rel: str, is_append: bool)` … kind は `summary` / `entity` / `concept`。`target_rel` は書き込み先（新規なら未存在のパス、追記なら既存ページ）
  - `Proposal(id: str, source_rel: str, source_hash: str, created: str, pages: tuple[PageDraft, ...], base_hashes: dict[str, str], status: str)` … `base_hashes` は追記先の提案時ハッシュ。status は `pending` / `approved` / `rejected`
- Produces（state.py）:
  - `file_hash(path: Path) -> str`（sha256 の16進）
  - `load_state(path: Path) -> dict` … 無ければ `{"sources": {}}`
  - `save_state(path: Path, state: dict) -> None`
  - `changed_sources(vault: Vault, state: dict) -> list[tuple[str, str]]` … `10_sources/*.md` のうち、state の記録と違うハッシュのものを `(rel, hash)` で rel 順に返す（README.md は除く）

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_compile_state.py`:
```python
import json
from pathlib import Path

from vault_lint.compile.state import changed_sources, file_hash, load_state, save_state
from vault_lint.vault.repo import Vault


def _vault(tmp_path: Path) -> Vault:
    (tmp_path / "10_sources").mkdir()
    (tmp_path / "10_sources" / "a.md").write_text("A\n", encoding="utf-8")
    (tmp_path / "10_sources" / "b.md").write_text("B\n", encoding="utf-8")
    (tmp_path / "10_sources" / "README.md").write_text("readme\n", encoding="utf-8")
    return Vault(tmp_path)


def test_file_hash_is_stable_hex(tmp_path: Path):
    p = tmp_path / "x.md"
    p.write_text("abc", encoding="utf-8")
    assert file_hash(p) == file_hash(p)
    assert len(file_hash(p)) == 64


def test_load_state_missing_returns_empty(tmp_path: Path):
    assert load_state(tmp_path / "state.json") == {"sources": {}}


def test_save_and_load_roundtrip(tmp_path: Path):
    p = tmp_path / "reports" / "state.json"
    save_state(p, {"sources": {"10_sources/a.md": "h"}})
    assert json.loads(p.read_text(encoding="utf-8")) == {"sources": {"10_sources/a.md": "h"}}
    assert load_state(p) == {"sources": {"10_sources/a.md": "h"}}


def test_changed_sources_detects_new_and_modified_and_skips_readme(tmp_path: Path):
    v = _vault(tmp_path)
    all_changed = changed_sources(v, {"sources": {}})
    assert [rel for rel, _ in all_changed] == ["10_sources/a.md", "10_sources/b.md"]
    state = {"sources": {rel: h for rel, h in all_changed}}
    assert changed_sources(v, state) == []
    (tmp_path / "10_sources" / "b.md").write_text("B2\n", encoding="utf-8")
    v.refresh()
    assert [rel for rel, _ in changed_sources(v, state)] == ["10_sources/b.md"]
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_state.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/compile/__init__.py` は空。

`src/vault_lint/compile/types.py`:
```python
from __future__ import annotations

from dataclasses import dataclass, field

PAGE_KINDS = ("summary", "entity", "concept")
KIND_FOLDER = {"summary": "20_summaries", "entity": "30_entities", "concept": "40_concepts"}


@dataclass(frozen=True)
class CitedSentence:
    text: str
    paragraphs: tuple[int, ...]


@dataclass(frozen=True)
class PageDraft:
    kind: str
    title: str
    aliases: tuple[str, ...]
    summary_line: str
    sentences: tuple[CitedSentence, ...]
    target_rel: str
    is_append: bool


@dataclass(frozen=True)
class Proposal:
    id: str
    source_rel: str
    source_hash: str
    created: str
    pages: tuple[PageDraft, ...]
    base_hashes: dict[str, str] = field(default_factory=dict)
    status: str = "pending"
```

`src/vault_lint/compile/state.py`:
```python
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from vault_lint.vault.repo import Vault

SOURCES_DIR = "10_sources"
_SKIP_NAMES = {"README.md"}


def file_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_state(path: Path) -> dict:
    path = Path(path)
    if not path.is_file():
        return {"sources": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
        raise ValueError(f"state ファイルの形式が不正です: {path}")
    return data


def save_state(path: Path, state: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def changed_sources(vault: Vault, state: dict) -> list[tuple[str, str]]:
    known = state.get("sources", {})
    out: list[tuple[str, str]] = []
    for rel in vault.iter_rels(folders=(SOURCES_DIR,)):
        if Path(rel).name in _SKIP_NAMES:
            continue
        h = file_hash(vault.root / rel)
        if known.get(rel) != h:
            out.append((rel, h))
    return out
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_state.py -q`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/compile tests/test_compile_state.py
git commit -m "feat: compile の型と資料ハッシュ状態を追加"
```

---

### Task 3: プロンプトとスキーマ、応答の検証

**Files:**
- Create: `src/vault_lint/compile/prompt.py`, `src/vault_lint/compile/parse.py`
- Test: `tests/test_compile_prompt.py`, `tests/test_compile_parse.py`

**Interfaces:**
- Produces（prompt.py）:
  - `RESPONSE_SCHEMA: dict`（JSON Schema）
  - `build_prompt(source_rel: str, paragraphs: list[Paragraph], existing_pages: list[tuple[str, str, tuple[str, ...]]]) -> str` … existing_pages は `(rel, title, aliases)`
- Produces（parse.py）:
  - `parse_response(data: dict, source_rel: str, paragraph_count: int, vault: Vault) -> list[PageDraft]` … 検証に失敗したら `ValueError`（理由付き）。既存ページ一致（`existing_rel`）は `vault.exists` で確認して追記に、無ければ新規に
  - `sanitize_filename(title: str) -> str`

応答の JSON の形:
```json
{
  "summary": {"title": "...", "aliases": ["..."], "summary_line": "一行説明", "sentences": [{"text": "…。", "paragraphs": [1, 2]}]},
  "pages": [
    {"kind": "entity" | "concept", "title": "...", "aliases": [...], "summary_line": "...", "existing_rel": "40_concepts/x.md" | null, "sentences": [{"text": "…。", "paragraphs": [3]}]}
  ]
}
```

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_compile_prompt.py`:
```python
from vault_lint.compile.prompt import RESPONSE_SCHEMA, build_prompt
from vault_lint.models import Paragraph


def test_build_prompt_contains_numbered_paragraphs_and_existing_pages():
    ps = [Paragraph(1, "一つ目。"), Paragraph(2, "二つ目。")]
    existing = [("40_concepts/教師あり学習.md", "教師あり学習", ("Supervised Learning",))]
    p = build_prompt("10_sources/機械学習.md", ps, existing)
    assert "p1: 一つ目。" in p
    assert "p2: 二つ目。" in p
    assert "40_concepts/教師あり学習.md" in p
    assert "Supervised Learning" in p
    assert "10_sources/機械学習.md" in p


def test_schema_requires_summary_and_pages():
    assert set(RESPONSE_SCHEMA["required"]) == {"summary", "pages"}
    assert RESPONSE_SCHEMA["properties"]["pages"]["items"]["properties"]["kind"]["enum"] == ["entity", "concept"]
```

`tests/test_compile_parse.py`:
```python
from pathlib import Path

import pytest

from vault_lint.compile.parse import parse_response, sanitize_filename
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _ok():
    return {
        "summary": {"title": "機械学習の要約", "aliases": ["ML summary"], "summary_line": "機械学習の概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [
            {"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き学習",
             "existing_rel": "40_concepts/教師あり学習.md", "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]},
            {"kind": "entity", "title": "架空/人物:A", "aliases": ["A氏"], "summary_line": "人物",
             "existing_rel": None, "sentences": [{"text": "登場する。", "paragraphs": [3]}]},
        ],
    }


def test_parse_ok_maps_to_drafts_with_targets():
    v = Vault(FIXTURE)
    drafts = parse_response(_ok(), "10_sources/機械学習.md", paragraph_count=3, vault=v)
    assert [d.kind for d in drafts] == ["summary", "concept", "entity"]
    assert drafts[0].target_rel == "20_summaries/機械学習.md" and not drafts[0].is_append
    assert drafts[1].target_rel == "40_concepts/教師あり学習.md" and drafts[1].is_append
    assert drafts[2].target_rel == "30_entities/架空_人物_A.md" and not drafts[2].is_append
    assert drafts[2].sentences[0].paragraphs == (3,)


def test_parse_rejects_out_of_range_paragraph():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["paragraphs"] = [9]
    with pytest.raises(ValueError, match="p9"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_parse_rejects_sentence_without_citation_and_empty_text():
    v = Vault(FIXTURE)
    bad = _ok()
    bad["summary"]["sentences"][0]["paragraphs"] = []
    with pytest.raises(ValueError, match="出典"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)
    bad = _ok()
    bad["pages"][0]["sentences"][0]["text"] = "  "
    with pytest.raises(ValueError, match="空"):
        parse_response(bad, "10_sources/機械学習.md", 3, v)


def test_parse_existing_rel_that_does_not_exist_becomes_new_page():
    v = Vault(FIXTURE)
    d = _ok()
    d["pages"][0]["existing_rel"] = "40_concepts/ない.md"
    drafts = parse_response(d, "10_sources/機械学習.md", 3, v)
    assert drafts[1].target_rel == "40_concepts/教師あり学習.md"
    assert drafts[1].is_append is True  # 同名ページが実在するので追記になる


def test_sanitize_filename():
    assert sanitize_filename('a/b\\c:d*e?f"g<h>i|j') == "a_b_c_d_e_f_g_h_i_j"
    assert sanitize_filename("  空白  ") == "空白"
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_prompt.py tests/test_compile_parse.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/compile/prompt.py`:
```python
from __future__ import annotations

from vault_lint.models import Paragraph

_SENTENCE = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "paragraphs": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["text", "paragraphs"],
}
_PAGE_COMMON = {
    "title": {"type": "string"},
    "aliases": {"type": "array", "items": {"type": "string"}},
    "summary_line": {"type": "string"},
    "sentences": {"type": "array", "items": _SENTENCE},
}
RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "summary": {"type": "object", "properties": dict(_PAGE_COMMON), "required": list(_PAGE_COMMON)},
        "pages": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    **_PAGE_COMMON,
                    "kind": {"type": "string", "enum": ["entity", "concept"]},
                    "existing_rel": {"type": ["string", "null"]},
                },
                "required": [*_PAGE_COMMON, "kind", "existing_rel"],
            },
        },
    },
    "required": ["summary", "pages"],
}

_INSTRUCTIONS = """あなたは個人の知識ベース（Obsidian Vault）の編纂者です。以下の資料を読み、JSON で次を返してください。

1. summary: 資料全体の要約ページ。
2. pages: 資料に登場する重要な人物・組織・製品（kind=entity）と、概念・手法・テーマ（kind=concept）のページ。3〜8件。

規則:
- すべての文（sentences[].text）は資料の内容だけから書き、必ず根拠となる段落番号を paragraphs に1つ以上入れる。
- 資料に書かれていないことを書かない。推測や一般知識を足さない。
- 文は日本語で、1文ずつ分ける（1つの text に複数の文を入れない）。
- 既存ページ一覧に同じ対象があれば、その rel を existing_rel に入れる（別名も見る）。無ければ null。
- aliases には日本語と英語の別名を入れる（無ければ空配列）。
- summary_line は目次に載せる一行説明（40字以内）。
"""


def build_prompt(
    source_rel: str,
    paragraphs: list[Paragraph],
    existing_pages: list[tuple[str, str, tuple[str, ...]]],
) -> str:
    numbered = "\n".join(f"p{p.index}: {p.text}" for p in paragraphs)
    if existing_pages:
        existing = "\n".join(
            f"- {rel} | {title}" + (f" | 別名: {', '.join(aliases)}" if aliases else "")
            for rel, title, aliases in existing_pages
        )
    else:
        existing = "（まだありません）"
    return (
        f"{_INSTRUCTIONS}\n"
        f"## 資料: {source_rel}\n\n{numbered}\n\n"
        f"## 既存ページ一覧（rel | タイトル | 別名）\n{existing}\n"
    )
```

`src/vault_lint/compile/parse.py`:
```python
from __future__ import annotations

import re
from pathlib import Path

from vault_lint.compile.types import KIND_FOLDER, CitedSentence, PageDraft
from vault_lint.vault.repo import Vault

_BAD_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_filename(title: str) -> str:
    return _BAD_CHARS.sub("_", title).strip()


def _sentences(items: object, where: str, paragraph_count: int) -> tuple[CitedSentence, ...]:
    if not isinstance(items, list) or not items:
        raise ValueError(f"{where}: sentences が空です")
    out = []
    for i, s in enumerate(items):
        text = str(s.get("text", "")).strip() if isinstance(s, dict) else ""
        if not text:
            raise ValueError(f"{where}: {i + 1}文目の text が空です")
        paras = s.get("paragraphs") if isinstance(s, dict) else None
        if not isinstance(paras, list) or not paras:
            raise ValueError(f"{where}: 「{text[:20]}」に出典の段落番号がありません")
        nums = []
        for n in paras:
            if not isinstance(n, int) or not 1 <= n <= paragraph_count:
                raise ValueError(f"{where}: 段落 p{n} は存在しません（資料は {paragraph_count} 段落）")
            nums.append(n)
        out.append(CitedSentence(text=text, paragraphs=tuple(dict.fromkeys(nums))))
    return tuple(out)


def _aliases(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(a).strip() for a in value if str(a).strip())


def _resolve_target(kind: str, title: str, existing_rel: object, vault: Vault) -> tuple[str, bool]:
    if isinstance(existing_rel, str) and existing_rel and vault.exists(existing_rel):
        return existing_rel, True
    rel = f"{KIND_FOLDER[kind]}/{sanitize_filename(title)}.md"
    return rel, vault.exists(rel)


def parse_response(data: dict, source_rel: str, paragraph_count: int, vault: Vault) -> list[PageDraft]:
    if not isinstance(data, dict) or "summary" not in data or "pages" not in data:
        raise ValueError("応答に summary / pages がありません")
    summary = data["summary"]
    if not isinstance(summary, dict) or not str(summary.get("title", "")).strip():
        raise ValueError("summary の title が空です")
    stem = Path(source_rel).stem
    drafts = [
        PageDraft(
            kind="summary",
            title=str(summary["title"]).strip(),
            aliases=_aliases(summary.get("aliases")),
            summary_line=str(summary.get("summary_line", "")).strip(),
            sentences=_sentences(summary.get("sentences"), "summary", paragraph_count),
            target_rel=f"{KIND_FOLDER['summary']}/{sanitize_filename(stem)}.md",
            is_append=vault.exists(f"{KIND_FOLDER['summary']}/{sanitize_filename(stem)}.md"),
        )
    ]
    pages = data["pages"]
    if not isinstance(pages, list):
        raise ValueError("pages が配列ではありません")
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            raise ValueError(f"pages[{i}] が不正です")
        kind = page.get("kind")
        if kind not in ("entity", "concept"):
            raise ValueError(f"pages[{i}] の kind が不正です: {kind}")
        title = str(page.get("title", "")).strip()
        if not title:
            raise ValueError(f"pages[{i}] の title が空です")
        target_rel, is_append = _resolve_target(kind, title, page.get("existing_rel"), vault)
        drafts.append(
            PageDraft(
                kind=kind,
                title=title,
                aliases=_aliases(page.get("aliases")),
                summary_line=str(page.get("summary_line", "")).strip(),
                sentences=_sentences(page.get("sentences"), f"pages[{i}] {title}", paragraph_count),
                target_rel=target_rel,
                is_append=is_append,
            )
        )
    return drafts
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_prompt.py tests/test_compile_parse.py -q`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/compile/prompt.py src/vault_lint/compile/parse.py tests/test_compile_prompt.py tests/test_compile_parse.py
git commit -m "feat: compile のプロンプト・スキーマ・応答検証を追加"
```

---

### Task 4: Markdown の描画（新規ページと追記断片）

**Files:**
- Create: `src/vault_lint/compile/render.py`
- Test: `tests/test_compile_render.py`

**Interfaces:**
- Produces:
  - `render_new_page(draft: PageDraft, source_rel: str, date: str) -> str` … frontmatter 付きの完全なページ
  - `render_append_fragment(draft: PageDraft, source_rel: str, date: str) -> str` … 既存ページ末尾に足す断片（先頭は空行、`## <資料stem> より（date）` 見出し、文）
  - `render_sentences(sentences, source_rel) -> str` … 1文1行、各行末に `[[10_sources/<stem>#pN]]` を段落数ぶん

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_compile_render.py`:
```python
from vault_lint.compile.render import render_append_fragment, render_new_page, render_sentences
from vault_lint.compile.types import CitedSentence, PageDraft
from vault_lint.vault.frontmatter import split_frontmatter
from vault_lint.vault.sentences import split_sentences


def _draft(kind="concept", is_append=False):
    return PageDraft(
        kind=kind, title="教師あり学習", aliases=("Supervised Learning",), summary_line="ラベル付き学習",
        sentences=(CitedSentence("正解ラベルを使う。", (2,)), CitedSentence("回帰と分類がある。", (2, 3))),
        target_rel="40_concepts/教師あり学習.md", is_append=is_append,
    )


def test_render_sentences_one_per_line_with_citations():
    s = render_sentences(_draft().sentences, "10_sources/機械学習.md")
    assert s.split("\n") == [
        "正解ラベルを使う。[[10_sources/機械学習#p2]]",
        "回帰と分類がある。[[10_sources/機械学習#p2]][[10_sources/機械学習#p3]]",
    ]


def test_render_new_page_has_schema_frontmatter_and_is_lint_clean():
    page = render_new_page(_draft(), "10_sources/機械学習.md", "2026-09-14")
    fm, body, offset = split_frontmatter(page)
    assert fm["type"] == "concept" and fm["status"] == "draft"
    assert fm["created"] == "2026-09-14" and fm["updated"] == "2026-09-14"
    assert fm["sources"] == ["[[10_sources/機械学習]]"]
    assert fm["aliases"] == ["Supervised Learning"]
    assert body.startswith("# 教師あり学習\n")
    sentences = split_sentences(body, offset)
    assert len(sentences) == 2 and all(s.citations for s in sentences)


def test_render_append_fragment():
    frag = render_append_fragment(_draft(is_append=True), "10_sources/機械学習.md", "2026-09-14")
    assert frag.startswith("\n## 機械学習 より（2026-09-14）\n\n")
    assert "正解ラベルを使う。[[10_sources/機械学習#p2]]" in frag
    assert frag.endswith("\n")
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_render.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/compile/render.py`:
```python
from __future__ import annotations

from pathlib import Path

import yaml

from vault_lint.compile.types import CitedSentence, PageDraft


def _source_stem(source_rel: str) -> str:
    return Path(source_rel).stem


def render_sentences(sentences: tuple[CitedSentence, ...], source_rel: str) -> str:
    stem = _source_stem(source_rel)
    lines = []
    for s in sentences:
        marks = "".join(f"[[10_sources/{stem}#p{n}]]" for n in s.paragraphs)
        lines.append(f"{s.text}{marks}")
    return "\n".join(lines)


def render_new_page(draft: PageDraft, source_rel: str, date: str) -> str:
    fm = {
        "type": draft.kind,
        "status": "draft",
        "created": date,
        "updated": date,
        "sources": [f"[[10_sources/{_source_stem(source_rel)}]]"],
        "tags": [],
    }
    if draft.aliases:
        fm["aliases"] = list(draft.aliases)
    front = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).rstrip("\n")
    body = render_sentences(draft.sentences, source_rel)
    return f"---\n{front}\n---\n# {draft.title}\n\n{body}\n"


def render_append_fragment(draft: PageDraft, source_rel: str, date: str) -> str:
    body = render_sentences(draft.sentences, source_rel)
    return f"\n## {_source_stem(source_rel)} より（{date}）\n\n{body}\n"
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_render.py -q`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/compile/render.py tests/test_compile_render.py
git commit -m "feat: 提案ページの Markdown 描画を追加"
```

---

### Task 5: 提案ディレクトリの読み書き

**Files:**
- Create: `src/vault_lint/compile/proposals.py`
- Test: `tests/test_compile_proposals.py`

**Interfaces:**
- Produces:
  - `write_proposal(proposals_dir: Path, proposal: Proposal, rendered: dict[str, str]) -> Path` … `proposals_dir/<id>/manifest.json` と、rendered の各 `target_rel` を `new/<rel>` または `append/<rel>` に書く。戻り値は提案ディレクトリ
  - `list_proposals(proposals_dir: Path, status: str | None = "pending") -> list[Proposal]` … id 順
  - `load_proposal(proposals_dir: Path, proposal_id: str) -> Proposal` … 無ければ FileNotFoundError
  - `load_rendered(proposals_dir: Path, proposal: Proposal) -> dict[str, str]` … `target_rel -> 本文`
  - `set_status(proposals_dir: Path, proposal_id: str, status: str) -> None`
  - `new_proposal_id(source_rel: str, now: datetime) -> str` … `YYYYMMDD-HHMMSS_<stem>`

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_compile_proposals.py`:
```python
import json
from datetime import datetime
from pathlib import Path

import pytest

from vault_lint.compile.proposals import (
    list_proposals, load_proposal, load_rendered, new_proposal_id, set_status, write_proposal,
)
from vault_lint.compile.types import CitedSentence, PageDraft, Proposal


def _proposal(pid="20260914-120000_機械学習"):
    pages = (
        PageDraft("summary", "要約", (), "一行", (CitedSentence("文。", (1,)),), "20_summaries/機械学習.md", False),
        PageDraft("concept", "教師あり学習", (), "一行", (CitedSentence("文。", (2,)),), "40_concepts/教師あり学習.md", True),
    )
    return Proposal(pid, "10_sources/機械学習.md", "abc", "2026-09-14", pages, {"40_concepts/教師あり学習.md": "h1"})


def test_new_proposal_id():
    assert new_proposal_id("10_sources/機械学習.md", datetime(2026, 9, 14, 12, 0, 0)) == "20260914-120000_機械学習"


def test_write_and_load_roundtrip(tmp_path: Path):
    p = _proposal()
    rendered = {"20_summaries/機械学習.md": "---\n---\n# 要約\n", "40_concepts/教師あり学習.md": "\n## 追記\n"}
    d = write_proposal(tmp_path, p, rendered)
    assert d == tmp_path / p.id
    assert (d / "new" / "20_summaries" / "機械学習.md").read_text(encoding="utf-8") == rendered["20_summaries/機械学習.md"]
    assert (d / "append" / "40_concepts" / "教師あり学習.md").read_text(encoding="utf-8") == rendered["40_concepts/教師あり学習.md"]
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "pending" and manifest["source_rel"] == "10_sources/機械学習.md"
    loaded = load_proposal(tmp_path, p.id)
    assert loaded == p
    assert load_rendered(tmp_path, loaded) == rendered


def test_list_and_set_status(tmp_path: Path):
    write_proposal(tmp_path, _proposal("20260914-120000_a"), {"20_summaries/機械学習.md": "x", "40_concepts/教師あり学習.md": "y"})
    write_proposal(tmp_path, _proposal("20260914-110000_b"), {"20_summaries/機械学習.md": "x", "40_concepts/教師あり学習.md": "y"})
    assert [p.id for p in list_proposals(tmp_path)] == ["20260914-110000_b", "20260914-120000_a"]
    set_status(tmp_path, "20260914-110000_b", "approved")
    assert [p.id for p in list_proposals(tmp_path)] == ["20260914-120000_a"]
    assert [p.id for p in list_proposals(tmp_path, status=None)] == ["20260914-110000_b", "20260914-120000_a"]
    assert load_proposal(tmp_path, "20260914-110000_b").status == "approved"


def test_load_missing_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_proposal(tmp_path, "nope")
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_proposals.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/compile/proposals.py`:
```python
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
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_proposals.py -q`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/compile/proposals.py tests/test_compile_proposals.py
git commit -m "feat: 提案ディレクトリの読み書きを追加"
```

---

### Task 6: compile の実行本体（差分検出 → LLM → 検証 → 提案）

**Files:**
- Create: `src/vault_lint/compile/runner.py`
- Test: `tests/test_compile_runner.py`

**Interfaces:**
- Consumes: Task 2〜5 の全部、`Provider`（段階1）
- Produces:
  - `CompileReport(created: tuple[str, ...], skipped: tuple[tuple[str, str], ...], inbox_count: int)` … created は提案ID、skipped は `(source_rel, 理由)`
  - `run_compile(vault_root: Path, provider: Provider, proposals_dir: Path, state_path: Path, only: str | None = None, force: bool = False, now: datetime | None = None) -> CompileReport`
  - 動き: `changed_sources`（`only` 指定ならその1件、`force` なら state を無視）→ 各資料について段落分割、既存ページ一覧（LINT_FOLDERS の全ノートの rel / stem / aliases）、`build_prompt` → `provider.generate(prompt, RESPONSE_SCHEMA)` → `parse_response`。`ValueError`（検証失敗）なら同じプロンプトでもう1回だけ呼び、それでも駄目なら skipped に入れて次へ。成功なら描画して `write_proposal`。`base_hashes` は追記先の現在ハッシュ。state はここでは更新しない（承認時に更新）
  - `inbox_count` は `00_inbox/*.md`（README.md 除く）の件数。未整理の目安として CLI が表示する

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_compile_runner.py`:
```python
import shutil
from datetime import datetime
from pathlib import Path

from vault_lint.compile.proposals import list_proposals, load_rendered
from vault_lint.compile.runner import run_compile
from vault_lint.llm.provider import FakeProvider

FIXTURE = Path(__file__).parent / "fixtures" / "vault"
NOW = datetime(2026, 9, 14, 12, 0, 0)


def _vault(tmp_path: Path) -> Path:
    dst = tmp_path / "vault"
    shutil.copytree(FIXTURE, dst)
    (dst / "00_inbox").mkdir()
    (dst / "00_inbox" / "メモ.md").write_text("メモ\n", encoding="utf-8")
    return dst


def _good():
    return {
        "summary": {"title": "機械学習の要約", "aliases": [], "summary_line": "概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [{"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き",
                   "existing_rel": "40_concepts/教師あり学習.md",
                   "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]}],
    }


def test_compile_creates_proposal_for_changed_source(tmp_path: Path):
    vault = _vault(tmp_path)
    provider = FakeProvider(responses=[_good()])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == ("20260914-120000_機械学習",)
    assert rep.skipped == ()
    assert rep.inbox_count == 1
    props = list_proposals(tmp_path / "proposals")
    assert len(props) == 1
    p = props[0]
    assert p.source_rel == "10_sources/機械学習.md"
    assert [pg.target_rel for pg in p.pages] == ["20_summaries/機械学習.md", "40_concepts/教師あり学習.md"]
    assert p.pages[0].is_append is False and p.pages[1].is_append is True
    assert "40_concepts/教師あり学習.md" in p.base_hashes
    rendered = load_rendered(tmp_path / "proposals", p)
    assert "[[10_sources/機械学習#p1]]" in rendered["20_summaries/機械学習.md"]
    assert "p1: 機械学習は" in provider.calls[0]
    assert "40_concepts/教師あり学習.md" in provider.calls[0]
    assert not (vault / "20_summaries" / "機械学習.md").exists()  # vault には書かない


def test_compile_retries_once_then_skips(tmp_path: Path):
    vault = _vault(tmp_path)
    bad = _good()
    bad["summary"]["sentences"][0]["paragraphs"] = [99]
    provider = FakeProvider(responses=[bad, bad])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == ()
    assert len(rep.skipped) == 1 and rep.skipped[0][0] == "10_sources/機械学習.md" and "p99" in rep.skipped[0][1]
    assert len(provider.calls) == 2


def test_compile_retry_succeeds_on_second_call(tmp_path: Path):
    vault = _vault(tmp_path)
    bad = _good()
    bad["summary"]["sentences"] = []
    provider = FakeProvider(responses=[bad, _good()])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert len(rep.created) == 1 and len(provider.calls) == 2


def test_compile_skips_sources_already_in_state_unless_force(tmp_path: Path):
    vault = _vault(tmp_path)
    from vault_lint.compile.state import file_hash, save_state
    save_state(tmp_path / "state.json", {"sources": {"10_sources/機械学習.md": file_hash(vault / "10_sources" / "機械学習.md")}})
    rep = run_compile(vault, FakeProvider(), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == () and rep.skipped == ()
    rep = run_compile(vault, FakeProvider(responses=[_good()]), tmp_path / "proposals", tmp_path / "state.json", force=True, now=NOW)
    assert len(rep.created) == 1


def test_compile_only_one_source(tmp_path: Path):
    vault = _vault(tmp_path)
    (vault / "10_sources" / "別の資料.md").write_text("段落。\n", encoding="utf-8")
    provider = FakeProvider(responses=[_good()])
    rep = run_compile(vault, provider, tmp_path / "proposals", tmp_path / "state.json", only="10_sources/機械学習.md", now=NOW)
    assert rep.created == ("20260914-120000_機械学習",)
    assert len(provider.calls) == 1


def test_compile_provider_runtime_error_is_skipped_not_raised(tmp_path: Path):
    vault = _vault(tmp_path)
    rep = run_compile(vault, FakeProvider(responses=[]), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    assert rep.created == ()
    assert "応答が尽きました" in rep.skipped[0][1]
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_runner.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/compile/runner.py`:
```python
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
    vault = Vault(vault_root)
    now = now or datetime.now()
    date = now.date().isoformat()
    state = {"sources": {}} if force else load_state(state_path)
    targets = changed_sources(vault, state)
    if only is not None:
        if not vault.exists(only):
            raise FileNotFoundError(f"資料が見つかりません: {only}")
        targets = [(only, file_hash(vault.root / only))]
    created: list[str] = []
    skipped: list[tuple[str, str]] = []
    for source_rel, source_hash in targets:
        try:
            drafts = _generate_drafts(vault, provider, source_rel)
        except (ValueError, OSError) as e:
            skipped.append((source_rel, str(e)))
            continue
        base_hashes = {d.target_rel: file_hash(vault.root / d.target_rel) for d in drafts if d.is_append}
        proposal = Proposal(
            id=new_proposal_id(source_rel, now), source_rel=source_rel, source_hash=source_hash,
            created=date, pages=tuple(drafts), base_hashes=base_hashes,
        )
        write_proposal(proposals_dir, proposal, _render_all(drafts, source_rel, date))
        created.append(proposal.id)
    inbox = [r for r in vault.iter_rels(folders=(INBOX_DIR,)) if Path(r).name != "README.md"]
    return CompileReport(created=tuple(created), skipped=tuple(skipped), inbox_count=len(inbox))
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_runner.py -q`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/compile/runner.py tests/test_compile_runner.py
git commit -m "feat: compile の実行本体を追加（差分検出・LLM・検証・提案書き出し）"
```

---

### Task 7: 承認と却下の適用

**Files:**
- Create: `src/vault_lint/compile/apply.py`
- Test: `tests/test_compile_apply.py`

**Interfaces:**
- Produces:
  - `approve(vault_root: Path, proposals_dir: Path, proposal_id: str, state_path: Path, decisions_path: Path, date: str | None = None) -> list[str]` … 書き込んだ rel の一覧。手順: 提案を読む → status が pending でなければ `ValueError` → 追記先は `base_hashes` と現在のハッシュを比較、新規は `vault.exists` が False であることを確認（違えば `ValueError("提案作成後にファイルが変わりました: ...")`、何も書かない）→ 新規は `write_note`、追記は現在本文 + 断片を `write_note` → `90_system/index.md` を更新 → `90_system/log.md` に追記 → state の `sources[source_rel] = source_hash` → decisions.jsonl に追記 → status を approved に
  - `reject(proposals_dir: Path, proposal_id: str, decisions_path: Path, reason: str, date: str | None = None) -> None` … status を rejected に、decisions.jsonl に追記
  - `update_index(text: str, kind: str, rel: str, summary_line: str) -> str` … 純粋関数。kind → 見出し（summary→`## Sources`、entity→`## Entities`、concept→`## Concepts`）。その節に `- [[<rel without .md>]] — <summary_line>` を追加。節に `まだありません。` があれば置換、既に同じリンクがあれば何もしない、節が無ければ末尾に節を作る
  - `append_log(text: str, date: str, proposal_id: str, written: list[str]) -> str` … 末尾に `\n## <date> | compile approve <id>\n\n- <rel>\n...` を追加

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_compile_apply.py`:
```python
import json
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from vault_lint.compile.apply import append_log, approve, reject, update_index
from vault_lint.compile.proposals import load_proposal
from vault_lint.compile.runner import run_compile
from vault_lint.compile.state import load_state
from vault_lint.llm.provider import FakeProvider
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"
NOW = datetime(2026, 9, 14, 12, 0, 0)
INDEX = "# Index\n\n## Sources\n\nまだありません。\n\n## Concepts\n\n- [[40_concepts/既存]] — 既存\n"


def _good():
    return {
        "summary": {"title": "機械学習の要約", "aliases": [], "summary_line": "概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [{"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き",
                   "existing_rel": "40_concepts/教師あり学習.md",
                   "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]}],
    }


def _setup(tmp_path: Path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE, vault)
    (vault / "90_system" / "index.md").write_text(INDEX, encoding="utf-8")
    (vault / "90_system" / "log.md").write_text("# Log\n", encoding="utf-8")
    rep = run_compile(vault, FakeProvider(responses=[_good()]), tmp_path / "proposals", tmp_path / "state.json", now=NOW)
    return vault, rep.created[0]


def test_update_index_replaces_placeholder_and_appends_and_is_idempotent():
    t = update_index(INDEX, "summary", "20_summaries/機械学習.md", "概要")
    assert "## Sources\n\n- [[20_summaries/機械学習]] — 概要\n" in t and "まだありません" not in t.split("## Concepts")[0]
    t = update_index(t, "concept", "40_concepts/新規.md", "新")
    assert "- [[40_concepts/既存]] — 既存\n- [[40_concepts/新規]] — 新\n" in t
    assert update_index(t, "concept", "40_concepts/新規.md", "新") == t
    t = update_index(t, "entity", "30_entities/人.md", "人")
    assert t.rstrip().endswith("## Entities\n\n- [[30_entities/人]] — 人")


def test_append_log():
    t = append_log("# Log\n", "2026-09-14", "id1", ["a.md", "b.md"])
    assert t.endswith("\n## 2026-09-14 | compile approve id1\n\n- a.md\n- b.md\n")


def test_approve_writes_pages_index_log_state_decisions(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    written = approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert written == ["20_summaries/機械学習.md", "40_concepts/教師あり学習.md"]
    v = Vault(vault)
    summary = v.read_note("20_summaries/機械学習.md")
    assert summary.frontmatter["type"] == "summary"
    concept = (vault / "40_concepts" / "教師あり学習.md").read_text(encoding="utf-8")
    assert concept.startswith("---\ntype: concept") and "## 機械学習 より（2026-09-14）" in concept
    index = (vault / "90_system" / "index.md").read_text(encoding="utf-8")
    assert "- [[20_summaries/機械学習]] — 概要" in index
    assert "- [[40_concepts/教師あり学習]] — ラベル付き" in index
    log = (vault / "90_system" / "log.md").read_text(encoding="utf-8")
    assert f"compile approve {pid}" in log
    assert "10_sources/機械学習.md" in load_state(tmp_path / "state.json")["sources"]
    dec = [json.loads(l) for l in (tmp_path / "decisions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert dec[0]["proposal_id"] == pid and dec[0]["decision"] == "approved"
    assert load_proposal(tmp_path / "proposals", pid).status == "approved"


def test_approve_aborts_when_target_changed_and_writes_nothing(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    (vault / "40_concepts" / "教師あり学習.md").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="変わりました"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    assert not (vault / "20_summaries" / "機械学習.md").exists()
    assert load_proposal(tmp_path / "proposals", pid).status == "pending"


def test_approve_twice_is_rejected(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")
    with pytest.raises(ValueError, match="pending"):
        approve(vault, tmp_path / "proposals", pid, tmp_path / "state.json", tmp_path / "decisions.jsonl", date="2026-09-14")


def test_reject_records_reason(tmp_path: Path):
    vault, pid = _setup(tmp_path)
    reject(tmp_path / "proposals", pid, tmp_path / "decisions.jsonl", reason="要約が浅い", date="2026-09-14")
    assert load_proposal(tmp_path / "proposals", pid).status == "rejected"
    dec = json.loads((tmp_path / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert dec["decision"] == "rejected" and dec["reason"] == "要約が浅い"
    assert not (vault / "20_summaries" / "機械学習.md").exists()
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_apply.py -q`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/compile/apply.py`:
```python
from __future__ import annotations

import json
from datetime import date as _date
from pathlib import Path

from vault_lint.compile.proposals import load_proposal, load_rendered, set_status
from vault_lint.compile.state import file_hash, load_state, save_state
from vault_lint.compile.types import Proposal
from vault_lint.vault.repo import Vault

INDEX_REL = "90_system/index.md"
LOG_REL = "90_system/log.md"
_SECTION = {"summary": "## Sources", "entity": "## Entities", "concept": "## Concepts"}
_PLACEHOLDER = "まだありません。"


def _link(rel: str) -> str:
    return rel[:-3] if rel.endswith(".md") else rel


def update_index(text: str, kind: str, rel: str, summary_line: str) -> str:
    heading = _SECTION[kind]
    line = f"- [[{_link(rel)}]] — {summary_line}".rstrip(" —")
    if f"[[{_link(rel)}]]" in text:
        return text
    lines = text.split("\n")
    try:
        start = lines.index(heading)
    except ValueError:
        return text.rstrip("\n") + f"\n\n{heading}\n\n{line}\n"
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    section = lines[start + 1:end]
    section = [l for l in section if l.strip() != _PLACEHOLDER]
    while section and section[-1].strip() == "":
        section.pop()
    if not section or section == [""]:
        section = ["", line]
    else:
        section.append(line)
    new_lines = lines[:start + 1] + section + ([""] if end < len(lines) else [""]) + lines[end:]
    return "\n".join(new_lines)


def append_log(text: str, date: str, proposal_id: str, written: list[str]) -> str:
    items = "\n".join(f"- {rel}" for rel in written)
    return text.rstrip("\n") + f"\n\n## {date} | compile approve {proposal_id}\n\n{items}\n"


def _record_decision(decisions_path: Path, proposal: Proposal, decision: str, reason: str, date: str) -> None:
    decisions_path = Path(decisions_path)
    decisions_path.parent.mkdir(parents=True, exist_ok=True)
    row = {"proposal_id": proposal.id, "source_rel": proposal.source_rel, "decision": decision,
           "reason": reason, "date": date, "pages": [p.target_rel for p in proposal.pages]}
    with decisions_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _check_unchanged(vault: Vault, proposal: Proposal) -> None:
    for page in proposal.pages:
        path = vault.root / page.target_rel
        if page.is_append:
            if not path.is_file() or file_hash(path) != proposal.base_hashes.get(page.target_rel):
                raise ValueError(f"提案作成後にファイルが変わりました: {page.target_rel}")
        elif path.exists():
            raise ValueError(f"提案作成後にファイルが変わりました（新規予定のページが既に存在）: {page.target_rel}")


def approve(
    vault_root: Path, proposals_dir: Path, proposal_id: str, state_path: Path, decisions_path: Path,
    date: str | None = None,
) -> list[str]:
    date = date or _date.today().isoformat()
    vault = Vault(vault_root)
    proposal = load_proposal(proposals_dir, proposal_id)
    if proposal.status != "pending":
        raise ValueError(f"提案 {proposal_id} は pending ではありません（{proposal.status}）")
    _check_unchanged(vault, proposal)
    rendered = load_rendered(proposals_dir, proposal)
    written: list[str] = []
    for page in proposal.pages:
        if page.is_append:
            current = (vault.root / page.target_rel).read_text(encoding="utf-8-sig")
            vault.write_note(page.target_rel, current.rstrip("\n") + "\n" + rendered[page.target_rel])
        else:
            vault.write_note(page.target_rel, rendered[page.target_rel])
        written.append(page.target_rel)
    index_path = vault.root / INDEX_REL
    index_text = index_path.read_text(encoding="utf-8-sig") if index_path.is_file() else "# Index\n"
    for page in proposal.pages:
        index_text = update_index(index_text, page.kind, page.target_rel, page.summary_line)
    vault.write_note(INDEX_REL, index_text)
    log_path = vault.root / LOG_REL
    log_text = log_path.read_text(encoding="utf-8-sig") if log_path.is_file() else "# Log\n"
    vault.write_note(LOG_REL, append_log(log_text, date, proposal_id, written))
    state = load_state(state_path)
    state["sources"][proposal.source_rel] = proposal.source_hash
    save_state(state_path, state)
    _record_decision(decisions_path, proposal, "approved", "", date)
    set_status(proposals_dir, proposal_id, "approved")
    return written


def reject(proposals_dir: Path, proposal_id: str, decisions_path: Path, reason: str, date: str | None = None) -> None:
    date = date or _date.today().isoformat()
    proposal = load_proposal(proposals_dir, proposal_id)
    if proposal.status != "pending":
        raise ValueError(f"提案 {proposal_id} は pending ではありません（{proposal.status}）")
    _record_decision(decisions_path, proposal, "rejected", reason, date)
    set_status(proposals_dir, proposal_id, "rejected")
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_compile_apply.py -q`
Expected: 6 passed。`update_index` のテストが落ちる場合は、テストの期待文字列ではなく実装の行の組み立て（空行の扱い）を直す

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/compile/apply.py tests/test_compile_apply.py
git commit -m "feat: 提案の承認・却下（vault 書き込み、index/log/state/decisions 更新）を追加"
```

---

### Task 8: CLI（compile / proposals / approve / reject）と `.env` 読み込み

**Files:**
- Modify: `src/vault_lint/cli.py`, `src/vault_lint/llm/gemini.py`, `pyproject.toml`
- Test: `tests/test_cli_compile.py`、`tests/test_provider.py`（追記）

**Interfaces:**
- `vault-lint compile --vault PATH [--provider gemini|fake] [--proposals DIR] [--state FILE] [--only REL] [--force] [--env-file FILE]`
  - 既定: provider=gemini、proposals=`proposals`、state=`reports/state.json`
  - 出力: 作成した提案IDの一覧、飛ばした資料と理由、inbox 未整理件数。終了コード: 提案を1件以上作れば 0、対象が無ければ 0、飛ばした資料があれば 1
- `vault-lint proposals [--proposals DIR] [--all]` … pending（`--all` で全部）を `id  status  source_rel  pages数` で一覧
- `vault-lint approve ID --vault PATH [--proposals DIR] [--state FILE] [--decisions FILE]`
- `vault-lint reject ID [--proposals DIR] [--decisions FILE] --reason TEXT`
- `.env`: `--env-file` 指定があればそれ、無ければカレントの `.env` があれば読む（`python-dotenv` の `load_dotenv(path, override=False)`）。読む前に存在確認、無ければ何もしない
- `GeminiProvider`: キーは `GEMINI_API_KEY` → `GOOGLE_API_KEY` の順に見る。エラーメッセージは「環境変数 GEMINI_API_KEY（または GOOGLE_API_KEY）が設定されていません」

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_cli_compile.py`:
```python
import json
import shutil
from pathlib import Path

import pytest

from vault_lint import cli
from vault_lint.llm.provider import FakeProvider

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _good():
    return {
        "summary": {"title": "機械学習の要約", "aliases": [], "summary_line": "概要",
                    "sentences": [{"text": "機械学習はデータから学ぶ。", "paragraphs": [1]}]},
        "pages": [{"kind": "concept", "title": "教師あり学習", "aliases": [], "summary_line": "ラベル付き",
                   "existing_rel": "40_concepts/教師あり学習.md",
                   "sentences": [{"text": "正解ラベルを使う。", "paragraphs": [2]}]}],
    }


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    dst = tmp_path / "vault"
    shutil.copytree(FIXTURE, dst)
    (dst / "90_system" / "log.md").write_text("# Log\n", encoding="utf-8")
    return dst


def _args(tmp_path: Path, *rest: str) -> list[str]:
    return [*rest, "--proposals", str(tmp_path / "proposals")]


def test_compile_proposals_approve_flow(vault: Path, tmp_path: Path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[_good()]))
    code = cli.main(_args(tmp_path, "compile", "--vault", str(vault), "--provider", "fake",
                          "--state", str(tmp_path / "state.json")))
    out = capsys.readouterr().out
    assert code == 0
    assert "作成: 1" in out and "_機械学習" in out

    code = cli.main(_args(tmp_path, "proposals"))
    out = capsys.readouterr().out
    assert code == 0 and "pending" in out and "10_sources/機械学習.md" in out
    pid = [l for l in out.splitlines() if "pending" in l][0].split()[0]

    code = cli.main(_args(tmp_path, "approve", pid, "--vault", str(vault),
                          "--state", str(tmp_path / "state.json"), "--decisions", str(tmp_path / "decisions.jsonl")))
    out = capsys.readouterr().out
    assert code == 0 and "20_summaries/機械学習.md" in out
    assert (vault / "20_summaries" / "機械学習.md").exists()
    assert json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))["sources"]

    code = cli.main(_args(tmp_path, "proposals"))
    assert "pending" not in capsys.readouterr().out


def test_compile_exit_1_when_source_skipped(vault: Path, tmp_path: Path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[]))
    code = cli.main(_args(tmp_path, "compile", "--vault", str(vault), "--provider", "fake",
                          "--state", str(tmp_path / "state.json")))
    out = capsys.readouterr().out
    assert code == 1 and "飛ばした: 1" in out


def test_reject_flow(vault: Path, tmp_path: Path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "get_provider", lambda name: FakeProvider(responses=[_good()]))
    cli.main(_args(tmp_path, "compile", "--vault", str(vault), "--provider", "fake", "--state", str(tmp_path / "state.json")))
    pid = [l for l in capsys.readouterr().out.splitlines() if "_機械学習" in l][0].split()[-1]
    code = cli.main(_args(tmp_path, "reject", pid, "--decisions", str(tmp_path / "decisions.jsonl"), "--reason", "浅い"))
    assert code == 0
    row = json.loads((tmp_path / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["decision"] == "rejected" and row["reason"] == "浅い"


def test_approve_unknown_id_exits_2(vault: Path, tmp_path: Path, capsys):
    code = cli.main(_args(tmp_path, "approve", "nope", "--vault", str(vault)))
    assert code == 2 and "見つかりません" in capsys.readouterr().err


def test_env_file_is_loaded(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / "custom.env"
    env.write_text("GEMINI_API_KEY=dummy-key\n", encoding="utf-8")
    seen = {}

    def fake_get_provider(name):
        import os
        seen["key"] = os.environ.get("GEMINI_API_KEY")
        return FakeProvider(responses=[])

    monkeypatch.setattr(cli, "get_provider", fake_get_provider)
    vault = tmp_path / "v"
    (vault / "10_sources").mkdir(parents=True)
    cli.main(["compile", "--vault", str(vault), "--env-file", str(env), "--proposals", str(tmp_path / "p"),
              "--state", str(tmp_path / "s.json")])
    assert seen["key"] == "dummy-key"
```

`tests/test_provider.py` に追記:
```python
def test_gemini_accepts_google_api_key_env(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "x")
    import sys
    monkeypatch.setitem(sys.modules, "google", None)
    monkeypatch.setitem(sys.modules, "google.genai", None)
    with pytest.raises(ConfigError, match="google-genai"):
        get_provider("gemini")


def test_gemini_error_mentions_both_env_names(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(ConfigError, match="GOOGLE_API_KEY"):
        get_provider("gemini")
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_cli_compile.py tests/test_provider.py -q`
Expected: 新規テストが FAIL

- [ ] **Step 3: 実装**

`pyproject.toml` の `dependencies` に `"python-dotenv>=1.0"` を追加し、`.venv/Scripts/python -m pip install -e ".[dev]"` を実行。

`src/vault_lint/llm/gemini.py` の `__init__`:
```python
        key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise ConfigError("環境変数 GEMINI_API_KEY（または GOOGLE_API_KEY）が設定されていません")
```

`src/vault_lint/cli.py` を次の内容に置き換える（lint の挙動は変えない）:
```python
from __future__ import annotations

import argparse
import sys
from datetime import date as _date
from pathlib import Path

from vault_lint.compile.apply import approve as _approve
from vault_lint.compile.apply import reject as _reject
from vault_lint.compile.proposals import list_proposals
from vault_lint.compile.runner import run_compile
from vault_lint.lint.runner import run_lint
from vault_lint.llm.provider import ConfigError, get_provider

_ALL_KINDS = ("uncited", "broken_citation", "broken_link", "ambiguous_link", "orphan", "duplicate", "parse_error", "cited")
_FAIL_KINDS = ("uncited", "broken_citation", "broken_link", "ambiguous_link", "parse_error")
_DEFAULT_PROPOSALS = Path("proposals")
_DEFAULT_STATE = Path("reports/state.json")
_DEFAULT_DECISIONS = Path("reports/decisions.jsonl")


def _date_type(value: str) -> str:
    _date.fromisoformat(value)
    return value


def _load_env(env_file: Path | None) -> None:
    from dotenv import load_dotenv
    path = env_file if env_file is not None else Path(".env")
    if env_file is not None and not path.is_file():
        raise FileNotFoundError(f".env ファイルが見つかりません: {path}")
    if path.is_file():
        load_dotenv(path, override=False)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vault-lint", description="Obsidian Vault の点検と編纂")
    sub = p.add_subparsers(dest="command", required=True)

    lint = sub.add_parser("lint", help="出典・構造の点検を実行する")
    lint.add_argument("--vault", required=True, type=Path, help="vault のルート")
    lint.add_argument("--reports", type=Path, default=Path("reports"), help="JSON 報告の出力先")
    lint.add_argument("--date", default=None, type=_date_type, help="報告日 YYYY-MM-DD（既定は今日）")

    comp = sub.add_parser("compile", help="新規・変更資料から提案ページを生成する")
    comp.add_argument("--vault", required=True, type=Path)
    comp.add_argument("--provider", default="gemini", choices=("gemini", "fake"))
    comp.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    comp.add_argument("--state", type=Path, default=_DEFAULT_STATE)
    comp.add_argument("--only", default=None, help="この資料だけ（例: 10_sources/x.md）")
    comp.add_argument("--force", action="store_true", help="状態を無視して全資料を対象にする")
    comp.add_argument("--env-file", type=Path, default=None, help=".env のパス（既定はカレントの .env）")

    props = sub.add_parser("proposals", help="提案を一覧する")
    props.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    props.add_argument("--all", action="store_true", help="承認・却下済みも表示")

    ap = sub.add_parser("approve", help="提案を承認して vault に書き込む")
    ap.add_argument("id")
    ap.add_argument("--vault", required=True, type=Path)
    ap.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    ap.add_argument("--state", type=Path, default=_DEFAULT_STATE)
    ap.add_argument("--decisions", type=Path, default=_DEFAULT_DECISIONS)

    rj = sub.add_parser("reject", help="提案を却下する")
    rj.add_argument("id")
    rj.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    rj.add_argument("--decisions", type=Path, default=_DEFAULT_DECISIONS)
    rj.add_argument("--reason", required=True)
    return p


def _cmd_lint(args: argparse.Namespace) -> int:
    result = run_lint(args.vault, args.reports, args.date)
    for kind in _ALL_KINDS:
        print(f"{kind}: {result.counts.get(kind, 0)}")
    print(f"報告: {args.vault / '90_system' / 'lint_report.md'}")
    return 1 if any(result.counts.get(k, 0) for k in _FAIL_KINDS) else 0


def _cmd_compile(args: argparse.Namespace) -> int:
    _load_env(args.env_file)
    provider = get_provider(args.provider)
    rep = run_compile(args.vault, provider, args.proposals, args.state, only=args.only, force=args.force)
    print(f"作成: {len(rep.created)}")
    for pid in rep.created:
        print(f"  {pid}")
    print(f"飛ばした: {len(rep.skipped)}")
    for rel, reason in rep.skipped:
        print(f"  {rel}: {reason}")
    print(f"inbox 未整理: {rep.inbox_count}")
    return 1 if rep.skipped else 0


def _cmd_proposals(args: argparse.Namespace) -> int:
    items = list_proposals(args.proposals, status=None if args.all else "pending")
    if not items:
        print("提案はありません")
        return 0
    for p in items:
        print(f"{p.id}  {p.status}  {p.source_rel}  pages={len(p.pages)}")
    return 0


def _cmd_approve(args: argparse.Namespace) -> int:
    written = _approve(args.vault, args.proposals, args.id, args.state, args.decisions)
    for rel in written:
        print(f"書き込み: {rel}")
    return 0


def _cmd_reject(args: argparse.Namespace) -> int:
    _reject(args.proposals, args.id, args.decisions, args.reason)
    print(f"却下: {args.id}")
    return 0


_COMMANDS = {"lint": _cmd_lint, "compile": _cmd_compile, "proposals": _cmd_proposals,
             "approve": _cmd_approve, "reject": _cmd_reject}


def main(argv: list[str] | None = None) -> int:
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        args = _build_parser().parse_args(argv)
        return _COMMANDS[args.command](args)
    except (FileNotFoundError, FileExistsError, PermissionError, ValueError, OSError, ConfigError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest -q`
Expected: 全件 passed、カバレッジ 80% 以上

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src tests
git commit -m "feat: CLI に compile / proposals / approve / reject を追加し .env と GOOGLE_API_KEY に対応"
```

---

### Task 9: 実 vault で Gemini を使って1件通す（手動確認）

**Files:**
- Modify: `README.md`（compile の使い方を追記）
- vault 側: `C:/Users/iku19/Claude/Projects/second-brain-vault/10_sources/vault-lint設計書.md`（資料として設計書をコピー。frontmatter `type: source` を付ける）

- [ ] **Step 1: 資料を置く**

`docs/superpowers/specs/2026-09-14-vault-lint-design.md` の本文を、先頭に次の frontmatter を付けて `second-brain-vault/10_sources/vault-lint設計書.md` にコピーする。
```
---
type: source
status: reviewed
created: 2026-09-14
updated: 2026-09-14
sources: []
tags: [vault-lint, 就活]
---
```

- [ ] **Step 2: compile を実行**

Run（鍵の値は表示しない）:
```
cd C:/Users/iku19/Claude/Projects/vault-lint
.venv/Scripts/python -m vault_lint.cli compile --vault "C:/Users/iku19/Claude/Projects/second-brain-vault" --env-file "C:/Users/iku19/Claude/Projects/business-doc-rag-demo/.env" --only 10_sources/vault-lint設計書.md
```
Expected: `作成: 1`。失敗したら理由を報告に残す（レート制限、スキーマ不一致など）。`gemini-2.5-flash` が使えない場合は `GeminiProvider(model=...)` の既定を利用可能なモデルに変える

- [ ] **Step 3: 提案を確認して承認**

Run: `.venv/Scripts/python -m vault_lint.cli proposals`、生成された `proposals/<id>/new/...` を読み、文がすべて出典印付きであることを確認。次に
```
.venv/Scripts/python -m vault_lint.cli approve <id> --vault "C:/Users/iku19/Claude/Projects/second-brain-vault"
.venv/Scripts/python -m vault_lint.cli lint --vault "C:/Users/iku19/Claude/Projects/second-brain-vault"
```
Expected: 承認後の lint で `cited` が 1 以上、`broken_citation` が 0

- [ ] **Step 4: README に compile / proposals / approve / reject の使い方と、`.env`（`GEMINI_API_KEY` または `GOOGLE_API_KEY`）の説明を追記**

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: compile と承認フローの使い方を README に追記"
```

---

## 段階2の完了条件

- `compile → proposals → approve` が FakeProvider の結合テストで通る
- 実 vault で Gemini を使って1資料を提案→承認でき、承認後の lint で cited ≥ 1、broken_citation = 0
- 全テスト成功、カバレッジ 80% 以上
