# vault-lint 段階1 実装計画（vault層・LLM窓口・印なし検出）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 固定の小さなvaultに対して `vault-lint lint` を実行すると、出典印のない文・切れた出典・孤立ページ・切れたリンク・重複候補を検出し、Markdownの報告とJSONを出力できる状態にする。

**Architecture:** `src/vault_lint/` にvault層（Markdown解析）、LLM層（窓口と偽実装）、lint層（検出と報告）、CLIを置く。vaultはファイルとして読むだけで、段階1では書き込まない。LLMは段階1では呼ばず、窓口とテスト用の偽実装だけ用意する。

**Tech Stack:** Python 3.13、pytest、pyyaml、google-genai（窓口の実装のみ、段階1では実行しない）

**Spec:** `docs/superpowers/specs/2026-09-14-vault-lint-design.md`

## Global Constraints

- Python 3.13。仮想環境は `.venv`。テスト実行は `.venv/Scripts/python -m pytest`（Windows）
- `10_sources` は読み取り専用。書き込み関数はパス検査で拒否する
- 出典印の形式は `[[10_sources/<ファイル名>#p<段落番号>]]`。段落番号は資料を空行で分割した順で、見出しだけの塊は数えない
- lint の対象フォルダは `20_summaries`, `30_entities`, `40_concepts`
- 出力は `90_system/lint_report.md`（vault内）と `reports/lint_<YYYY-MM-DD>.json`（リポジトリ内）
- APIキーは環境変数 `GEMINI_API_KEY`。未設定なら明示的に失敗する
- 黙って空結果にしない。失敗は原因を出して止める
- コミットメッセージは `<type>: <説明>`（feat / fix / test / docs / chore）。日本語可

---

## ファイル構成

```
vault-lint/
  pyproject.toml
  README.md
  .gitignore
  src/vault_lint/
    __init__.py
    models.py            共通データ型（Note, Citation, Sentence, Paragraph, LintFinding, LintResult）
    vault/
      __init__.py
      frontmatter.py     frontmatter分離と本文開始行の算出
      links.py           wikiリンク抽出、出典印の解析
      sentences.py       本文の文分割
      paragraphs.py      資料の段落番号付け
      repo.py            Vault クラス（走査・読み取り・書き込み禁止パス検査）
    llm/
      __init__.py
      provider.py        Provider プロトコルと FakeProvider
      gemini.py          Gemini 実装（キー未設定で失敗）
    lint/
      __init__.py
      citations.py       文の3分類（uncited / broken_citation / cited）
      structure.py       孤立ページ・切れたリンク・重複候補
      report.py          Markdown と JSON の出力
      runner.py          lint 全体の実行
    cli.py               argparse の入口
  tests/
    fixtures/vault/      固定vault
    test_frontmatter.py
    test_links.py
    test_sentences.py
    test_paragraphs.py
    test_repo.py
    test_provider.py
    test_lint_citations.py
    test_lint_structure.py
    test_report.py
    test_cli.py
```

---

### Task 1: プロジェクト土台と固定vault

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `README.md`, `src/vault_lint/__init__.py`, `src/vault_lint/models.py`
- Create: `tests/fixtures/vault/` 一式

**Interfaces:**
- Produces: `models.py` の各データ型。以降の全タスクがこれを使う

- [ ] **Step 1: pyproject.toml を作る**

```toml
[project]
name = "vault-lint"
version = "0.1.0"
description = "Obsidian Vault の健全性を点検し、根拠のない文を検出する"
requires-python = ">=3.13"
dependencies = [
    "pyyaml>=6.0",
    "google-genai>=1.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-cov>=5.0"]

[project.scripts]
vault-lint = "vault_lint.cli:main"

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```

- [ ] **Step 2: .gitignore と README.md を作る**

`.gitignore`:
```
.venv/
__pycache__/
*.pyc
.pytest_cache/
.coverage
reports/
proposals/
.env
```

`README.md`:
```markdown
# vault-lint

Obsidian Vault の健全性を点検し、出典に裏付けられていない文を検出するツール。

設計書: docs/superpowers/specs/2026-09-14-vault-lint-design.md

## 開発

    python -m venv .venv
    .venv/Scripts/python -m pip install -e ".[dev]"
    .venv/Scripts/python -m pytest
```

- [ ] **Step 3: models.py を書く**

`src/vault_lint/__init__.py` は空ファイル。

`src/vault_lint/models.py`:
```python
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Note:
    """vault内の1ファイル。relはvaultルートからの相対パス（区切りは/）。"""
    path: Path
    rel: str
    frontmatter: dict
    body: str
    body_offset: int  # 本文1行目が元ファイルの何行目か（1始まり）


@dataclass(frozen=True)
class Citation:
    """出典印 [[10_sources/xxx#p3]] の解析結果。source_relは .md 付きに正規化する。"""
    source_rel: str
    paragraph: int
    raw: str


@dataclass(frozen=True)
class Sentence:
    text: str  # 出典印を取り除いた文
    line_no: int  # 元ファイルの行番号（1始まり）
    citations: tuple[Citation, ...]


@dataclass(frozen=True)
class Paragraph:
    index: int  # 1始まり
    text: str


@dataclass(frozen=True)
class LintFinding:
    kind: str  # uncited | broken_citation | cited | orphan | broken_link | duplicate
    note_rel: str
    line_no: int
    text: str
    detail: str = ""
    score: float | None = None


@dataclass(frozen=True)
class LintResult:
    date: str  # YYYY-MM-DD
    findings: tuple[LintFinding, ...]
    counts: dict[str, int] = field(default_factory=dict)
```

- [ ] **Step 4: 固定vaultを作る**

`tests/fixtures/vault/10_sources/機械学習.md`:
```markdown
---
type: source
created: 2026-09-14
---
# 機械学習

機械学習は、データから規則性を学習する手法である。統計学と密接に関係する。

教師あり学習では、正解ラベル付きのデータを用いる。

教師なし学習では、ラベルのないデータから構造を見つける。
```

`tests/fixtures/vault/20_summaries/機械学習の概要.md`:
```markdown
---
type: summary
sources: ["[[10_sources/機械学習]]"]
---
# 機械学習の概要

機械学習はデータから規則性を学ぶ手法である。[[10_sources/機械学習#p1]]
教師あり学習は正解ラベル付きデータを使う。[[10_sources/機械学習#p2]] 深層学習は2010年代に普及した。
強化学習は報酬で学ぶ。[[10_sources/機械学習#p9]]
関連: [[40_concepts/教師あり学習]] と [[40_concepts/存在しない概念]]
```

`tests/fixtures/vault/40_concepts/教師あり学習.md`:
```markdown
---
type: concept
aliases: ["Supervised Learning"]
---
# 教師あり学習

正解ラベル付きデータで学習する方式。[[10_sources/機械学習#p2]]
```

`tests/fixtures/vault/40_concepts/教師なし学習.md`:
```markdown
---
type: concept
---
# 教師なし学習

ラベルのないデータから構造を見つける方式。[[10_sources/機械学習#p3]]
```

`tests/fixtures/vault/40_concepts/Supervised Learning.md`:
```markdown
---
type: concept
---
# Supervised Learning

English page. [[10_sources/機械学習#p2]]
```

`tests/fixtures/vault/90_system/index.md`:
```markdown
# Index

- [[20_summaries/機械学習の概要]]
```

期待される検出結果（以降のタスクのテストの正解）:
- uncited: 「深層学習は2010年代に普及した。」(機械学習の概要 8行目)、「関連: …」(10行目)
- broken_citation: 「強化学習は報酬で学ぶ。」(9行目、p9 は存在しない)
- cited: 5件（概要7行目、8行目前半、教師あり学習、教師なし学習、Supervised Learning）
- orphan: `40_concepts/教師なし学習.md`, `40_concepts/Supervised Learning.md`
- broken_link: `40_concepts/存在しない概念`（概要10行目）
- duplicate: `40_concepts/教師あり学習.md` と `40_concepts/Supervised Learning.md`（別名一致）

- [ ] **Step 5: 仮想環境を作って動作確認**

Run:
```
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -c "import vault_lint.models"
```
Expected: エラーなし

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml .gitignore README.md src tests
git commit -m "chore: プロジェクト土台と固定vaultを追加"
```

---

### Task 2: frontmatter の分離

**Files:**
- Create: `src/vault_lint/vault/__init__.py`, `src/vault_lint/vault/frontmatter.py`
- Test: `tests/test_frontmatter.py`

**Interfaces:**
- Produces: `split_frontmatter(text: str) -> tuple[dict, str, int]` … (frontmatter, body, body_offset)

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_frontmatter.py`:
```python
from vault_lint.vault.frontmatter import split_frontmatter


def test_splits_frontmatter_and_body_with_offset():
    text = "---\ntype: summary\ntags: [a]\n---\n# 見出し\n本文\n"
    fm, body, offset = split_frontmatter(text)
    assert fm == {"type": "summary", "tags": ["a"]}
    assert body == "# 見出し\n本文\n"
    assert offset == 5


def test_no_frontmatter_returns_empty_dict_and_offset_1():
    fm, body, offset = split_frontmatter("# 見出し\n本文\n")
    assert fm == {}
    assert body == "# 見出し\n本文\n"
    assert offset == 1


def test_invalid_yaml_raises_with_reason():
    import pytest
    with pytest.raises(ValueError, match="frontmatter"):
        split_frontmatter("---\ntype: [unclosed\n---\nbody\n")
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_frontmatter.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/vault/__init__.py` は空ファイル。

`src/vault_lint/vault/frontmatter.py`:
```python
from __future__ import annotations

import yaml

_DELIM = "---"


def split_frontmatter(text: str) -> tuple[dict, str, int]:
    """先頭の --- ... --- を frontmatter として分離する。

    戻り値は (frontmatter, body, body_offset)。body_offset は本文1行目の行番号（1始まり）。
    frontmatter が無ければ ({}, text, 1)。YAML が壊れていれば ValueError。
    """
    lines = text.split("\n")
    if not lines or lines[0].strip() != _DELIM:
        return {}, text, 1
    for i in range(1, len(lines)):
        if lines[i].strip() == _DELIM:
            raw = "\n".join(lines[1:i])
            try:
                data = yaml.safe_load(raw) or {}
            except yaml.YAMLError as e:
                raise ValueError(f"frontmatter の YAML が不正です: {e}") from e
            if not isinstance(data, dict):
                raise ValueError("frontmatter は辞書である必要があります")
            body = "\n".join(lines[i + 1:])
            return data, body, i + 2
    return {}, text, 1
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_frontmatter.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/vault tests/test_frontmatter.py
git commit -m "feat: frontmatter の分離を追加"
```

---

### Task 3: wikiリンクと出典印の解析

**Files:**
- Create: `src/vault_lint/vault/links.py`
- Test: `tests/test_links.py`

**Interfaces:**
- Produces:
  - `extract_wikilinks(text: str) -> list[str]` … `[[target]]` / `[[target|alias]]` / `[[target#anchor]]` の target 部分（anchor 除く）
  - `parse_citations(text: str) -> list[Citation]` … `10_sources/...#pN` 形式のみ
  - `strip_citations(text: str) -> str`
  - `CITATION_RE` … 他モジュールが文末の印を検出するのに使う

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_links.py`:
```python
from vault_lint.vault.links import extract_wikilinks, parse_citations, strip_citations


def test_extract_wikilinks_returns_targets_without_anchor_or_alias():
    text = "a [[40_concepts/教師あり学習]] b [[x/y|別名]] c [[10_sources/機械学習#p2]]"
    assert extract_wikilinks(text) == ["40_concepts/教師あり学習", "x/y", "10_sources/機械学習"]


def test_parse_citations_only_matches_source_paragraph_form():
    text = "文。[[10_sources/機械学習#p2]] [[40_concepts/教師あり学習]] [[10_sources/foo.md#p12]]"
    cites = parse_citations(text)
    assert [(c.source_rel, c.paragraph) for c in cites] == [
        ("10_sources/機械学習.md", 2),
        ("10_sources/foo.md", 12),
    ]
    assert cites[0].raw == "[[10_sources/機械学習#p2]]"


def test_strip_citations_removes_only_citations():
    text = "文。[[10_sources/機械学習#p2]] [[40_concepts/教師あり学習]]"
    assert strip_citations(text) == "文。 [[40_concepts/教師あり学習]]"
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_links.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/vault/links.py`:
```python
from __future__ import annotations

import re

from vault_lint.models import Citation

WIKILINK_RE = re.compile(r"\[\[([^\]\|#]+)(?:#[^\]\|]*)?(?:\|[^\]]*)?\]\]")
CITATION_RE = re.compile(r"\[\[(10_sources/[^\]\|#]+)#p(\d+)\]\]")


def extract_wikilinks(text: str) -> list[str]:
    return [m.group(1).strip() for m in WIKILINK_RE.finditer(text)]


def _normalize_source(rel: str) -> str:
    rel = rel.strip()
    return rel if rel.endswith(".md") else rel + ".md"


def parse_citations(text: str) -> list[Citation]:
    return [
        Citation(source_rel=_normalize_source(m.group(1)), paragraph=int(m.group(2)), raw=m.group(0))
        for m in CITATION_RE.finditer(text)
    ]


def strip_citations(text: str) -> str:
    return CITATION_RE.sub("", text).strip()
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_links.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/vault/links.py tests/test_links.py
git commit -m "feat: wikiリンクと出典印の解析を追加"
```

---

### Task 4: 本文の文分割

**Files:**
- Create: `src/vault_lint/vault/sentences.py`
- Test: `tests/test_sentences.py`

**Interfaces:**
- Consumes: `parse_citations`, `strip_citations`, `CITATION_RE`（Task 3）
- Produces: `split_sentences(body: str, body_offset: int) -> list[Sentence]`

規則:
- 見出し行（`#` 始まり）、空行、frontmatter、コードブロック内は対象外
- 行頭の `- `、`* `、`1. `、`> ` は取り除く
- 文の終端は `。．！？!?` または「空白か行末の直前の `.`」
- 終端の直後に続く出典印は、その文に属する
- 終端のない行末までの残りも1文とする

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_sentences.py`:
```python
from vault_lint.vault.sentences import split_sentences


def test_splits_line_into_sentences_and_attaches_trailing_citations():
    body = "# 見出し\n\nAは甲。[[10_sources/s#p1]] Bは乙。\n"
    s = split_sentences(body, body_offset=5)
    assert [(x.text, x.line_no) for x in s] == [("Aは甲。", 7), ("Bは乙。", 7)]
    assert s[0].citations[0].paragraph == 1
    assert s[1].citations == ()


def test_skips_headings_code_blocks_and_strips_bullets():
    body = "- 箇条書き。\n```\ncode. here\n```\n> 引用だ。\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["箇条書き。", "引用だ。"]


def test_line_without_terminator_is_one_sentence():
    body = "関連: [[40_concepts/教師あり学習]] と [[x]]\n"
    s = split_sentences(body, body_offset=1)
    assert len(s) == 1
    assert s[0].text.startswith("関連:")
    assert s[0].citations == ()


def test_english_period_only_splits_before_space_or_end():
    body = "See file.md here. Next one.\n"
    s = split_sentences(body, body_offset=1)
    assert [x.text for x in s] == ["See file.md here.", "Next one."]
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_sentences.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/vault/sentences.py`:
```python
from __future__ import annotations

import re

from vault_lint.models import Sentence
from vault_lint.vault.links import CITATION_RE, parse_citations, strip_citations

_TERMINATOR = re.compile(r"[。．！？!?]|\.(?=\s|$)")
_TRAILING_CITATION = re.compile(r"\s*" + CITATION_RE.pattern)
_PREFIX = re.compile(r"^(?:[-*]\s+|\d+\.\s+|>\s+)+")


def _split_line(line: str) -> list[str]:
    out: list[str] = []
    pos = 0
    while pos < len(line):
        m = _TERMINATOR.search(line, pos)
        if not m:
            rest = line[pos:].strip()
            if rest:
                out.append(rest)
            break
        end = m.end()
        while (c := _TRAILING_CITATION.match(line, end)):
            end = c.end()
        chunk = line[pos:end].strip()
        if chunk:
            out.append(chunk)
        pos = end
    return out


def split_sentences(body: str, body_offset: int) -> list[Sentence]:
    result: list[Sentence] = []
    in_code = False
    for i, raw in enumerate(body.split("\n")):
        line_no = body_offset + i
        stripped = raw.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not stripped or stripped.startswith("#"):
            continue
        text = _PREFIX.sub("", stripped)
        for chunk in _split_line(text):
            result.append(
                Sentence(
                    text=strip_citations(chunk),
                    line_no=line_no,
                    citations=tuple(parse_citations(chunk)),
                )
            )
    return result
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_sentences.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/vault/sentences.py tests/test_sentences.py
git commit -m "feat: 本文の文分割を追加"
```

---

### Task 5: 資料の段落番号付け

**Files:**
- Create: `src/vault_lint/vault/paragraphs.py`
- Test: `tests/test_paragraphs.py`

**Interfaces:**
- Consumes: `split_frontmatter`（Task 2）
- Produces: `split_paragraphs(text: str) -> list[Paragraph]` … frontmatter を除き、空行で区切った塊に1始まりの番号。見出しだけの塊は数えない。番号は `[[...#pN]]` の N に対応する

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_paragraphs.py`:
```python
from pathlib import Path

from vault_lint.vault.paragraphs import split_paragraphs

FIXTURE = Path(__file__).parent / "fixtures" / "vault" / "10_sources" / "機械学習.md"


def test_numbers_paragraphs_skipping_frontmatter_and_heading_only_blocks():
    ps = split_paragraphs(FIXTURE.read_text(encoding="utf-8"))
    assert [p.index for p in ps] == [1, 2, 3]
    assert ps[0].text.startswith("機械学習は、")
    assert ps[1].text.startswith("教師あり学習では")
    assert ps[2].text.startswith("教師なし学習では")


def test_multiline_block_is_joined_with_newline():
    ps = split_paragraphs("一行目。\n二行目。\n\n次。\n")
    assert ps[0].text == "一行目。\n二行目。"
    assert ps[1].text == "次。"
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_paragraphs.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/vault/paragraphs.py`:
```python
from __future__ import annotations

from vault_lint.models import Paragraph
from vault_lint.vault.frontmatter import split_frontmatter


def _is_heading_only(block: list[str]) -> bool:
    return all(line.strip().startswith("#") for line in block)


def split_paragraphs(text: str) -> list[Paragraph]:
    _, body, _ = split_frontmatter(text)
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in body.split("\n"):
        if line.strip():
            current.append(line.rstrip())
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    result: list[Paragraph] = []
    for block in blocks:
        if _is_heading_only(block):
            continue
        result.append(Paragraph(index=len(result) + 1, text="\n".join(block)))
    return result
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_paragraphs.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/vault/paragraphs.py tests/test_paragraphs.py
git commit -m "feat: 資料の段落番号付けを追加"
```

---

### Task 6: Vault クラス（走査・読み取り・書き込み禁止）

**Files:**
- Create: `src/vault_lint/vault/repo.py`
- Test: `tests/test_repo.py`

**Interfaces:**
- Consumes: `split_frontmatter`（Task 2）、`split_paragraphs`（Task 5）
- Produces:
  - `class Vault(root: Path)`
  - `Vault.LINT_FOLDERS = ("20_summaries", "30_entities", "40_concepts")`
  - `Vault.iter_notes(folders: tuple[str, ...] | None = LINT_FOLDERS) -> list[Note]` … None なら vault 内の全 .md（`.obsidian` 除く）。rel 順にソート
  - `Vault.read_note(rel: str) -> Note`
  - `Vault.exists(rel: str) -> bool`
  - `Vault.resolve_link(target: str) -> str | None` … `40_concepts/教師あり学習` や `教師あり学習` を実在する rel（.md付き）に解決。見つからなければ None
  - `Vault.source_paragraphs(source_rel: str) -> list[Paragraph]` … 無ければ FileNotFoundError
  - `Vault.write_note(rel: str, text: str) -> None` … `10_sources/` 配下なら PermissionError

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_repo.py`:
```python
from pathlib import Path

import pytest

from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def test_iter_notes_default_folders_and_sorted():
    v = Vault(FIXTURE)
    rels = [n.rel for n in v.iter_notes()]
    assert rels == [
        "20_summaries/機械学習の概要.md",
        "40_concepts/Supervised Learning.md",
        "40_concepts/教師あり学習.md",
        "40_concepts/教師なし学習.md",
    ]


def test_iter_notes_all_includes_sources_and_system():
    v = Vault(FIXTURE)
    rels = [n.rel for n in v.iter_notes(folders=None)]
    assert "10_sources/機械学習.md" in rels
    assert "90_system/index.md" in rels


def test_read_note_has_frontmatter_body_and_offset():
    n = Vault(FIXTURE).read_note("20_summaries/機械学習の概要.md")
    assert n.frontmatter["type"] == "summary"
    assert n.body.startswith("# 機械学習の概要")
    assert n.body_offset == 5


def test_resolve_link_by_rel_and_by_basename():
    v = Vault(FIXTURE)
    assert v.resolve_link("40_concepts/教師あり学習") == "40_concepts/教師あり学習.md"
    assert v.resolve_link("教師あり学習") == "40_concepts/教師あり学習.md"
    assert v.resolve_link("40_concepts/存在しない概念") is None


def test_source_paragraphs_and_missing_source():
    v = Vault(FIXTURE)
    assert len(v.source_paragraphs("10_sources/機械学習.md")) == 3
    with pytest.raises(FileNotFoundError):
        v.source_paragraphs("10_sources/ない.md")


def test_write_note_refuses_sources(tmp_path: Path):
    v = Vault(tmp_path)
    with pytest.raises(PermissionError):
        v.write_note("10_sources/x.md", "text")
    v.write_note("20_summaries/x.md", "text")
    assert (tmp_path / "20_summaries" / "x.md").read_text(encoding="utf-8") == "text"
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_repo.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/vault/repo.py`:
```python
from __future__ import annotations

from pathlib import Path

from vault_lint.models import Note, Paragraph
from vault_lint.vault.frontmatter import split_frontmatter
from vault_lint.vault.paragraphs import split_paragraphs

_READONLY_PREFIX = "10_sources/"
_SKIP_DIRS = {".obsidian", ".git"}


class Vault:
    LINT_FOLDERS: tuple[str, ...] = ("20_summaries", "30_entities", "40_concepts")

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        if not self.root.is_dir():
            raise FileNotFoundError(f"vault が見つかりません: {self.root}")

    def _rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def _all_md(self) -> list[Path]:
        files = [
            p for p in self.root.rglob("*.md")
            if not any(part in _SKIP_DIRS for part in p.relative_to(self.root).parts)
        ]
        return sorted(files, key=lambda p: self._rel(p))

    def iter_notes(self, folders: tuple[str, ...] | None = LINT_FOLDERS) -> list[Note]:
        notes = []
        for p in self._all_md():
            rel = self._rel(p)
            if folders is not None and not any(rel.startswith(f + "/") for f in folders):
                continue
            notes.append(self.read_note(rel))
        return notes

    def exists(self, rel: str) -> bool:
        return (self.root / rel).is_file()

    def read_note(self, rel: str) -> Note:
        path = self.root / rel
        text = path.read_text(encoding="utf-8")
        fm, body, offset = split_frontmatter(text)
        return Note(path=path, rel=rel, frontmatter=fm, body=body, body_offset=offset)

    def resolve_link(self, target: str) -> str | None:
        target = target.strip()
        candidate = target if target.endswith(".md") else target + ".md"
        if self.exists(candidate):
            return candidate
        stem = Path(target).name
        stem = stem[:-3] if stem.endswith(".md") else stem
        matches = [self._rel(p) for p in self._all_md() if p.stem == stem]
        return matches[0] if len(matches) == 1 else None

    def source_paragraphs(self, source_rel: str) -> list[Paragraph]:
        path = self.root / source_rel
        if not path.is_file():
            raise FileNotFoundError(f"資料が見つかりません: {source_rel}")
        return split_paragraphs(path.read_text(encoding="utf-8"))

    def write_note(self, rel: str, text: str) -> None:
        if rel.replace("\\", "/").startswith(_READONLY_PREFIX):
            raise PermissionError(f"{_READONLY_PREFIX} は読み取り専用です: {rel}")
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_repo.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/vault/repo.py tests/test_repo.py
git commit -m "feat: Vault クラス（走査・読み取り・書き込み禁止）を追加"
```

---

### Task 7: LLM窓口（Provider・偽実装・Gemini）

**Files:**
- Create: `src/vault_lint/llm/__init__.py`, `src/vault_lint/llm/provider.py`, `src/vault_lint/llm/gemini.py`
- Test: `tests/test_provider.py`

**Interfaces:**
- Produces:
  - `class Provider(Protocol)`: `generate(prompt: str, schema: dict) -> dict`、`embed(texts: list[str]) -> list[list[float]]`
  - `class FakeProvider(responses: list[dict] | None = None, dim: int = 8)`: generate は responses を順に返し、尽きたら RuntimeError。embed は文字列のハッシュから決定的なベクトルを返す
  - `class GeminiProvider(api_key: str | None = None, model: str = "gemini-2.5-flash", embed_model: str = "gemini-embedding-001")`: api_key が None なら環境変数 `GEMINI_API_KEY`。無ければ `ConfigError`
  - `class ConfigError(Exception)`
  - `get_provider(name: str) -> Provider` … "gemini" | "fake"

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_provider.py`:
```python
import pytest

from vault_lint.llm.provider import ConfigError, FakeProvider, get_provider


def test_fake_provider_returns_responses_in_order_then_fails():
    p = FakeProvider(responses=[{"a": 1}, {"a": 2}])
    assert p.generate("x", {}) == {"a": 1}
    assert p.generate("y", {}) == {"a": 2}
    with pytest.raises(RuntimeError):
        p.generate("z", {})


def test_fake_embed_is_deterministic_and_sized():
    p = FakeProvider(dim=4)
    a = p.embed(["こんにちは", "world"])
    b = p.embed(["こんにちは", "world"])
    assert a == b
    assert len(a) == 2 and len(a[0]) == 4


def test_gemini_without_key_raises_config_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        get_provider("gemini")


def test_unknown_provider_name():
    with pytest.raises(ConfigError):
        get_provider("nope")
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_provider.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/llm/__init__.py` は空ファイル。

`src/vault_lint/llm/provider.py`:
```python
from __future__ import annotations

import hashlib
from typing import Protocol


class ConfigError(Exception):
    """設定不足（APIキーなど）。"""


class Provider(Protocol):
    def generate(self, prompt: str, schema: dict) -> dict: ...
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeProvider:
    def __init__(self, responses: list[dict] | None = None, dim: int = 8) -> None:
        self._responses = list(responses or [])
        self._dim = dim
        self.calls: list[str] = []

    def generate(self, prompt: str, schema: dict) -> dict:
        self.calls.append(prompt)
        if not self._responses:
            raise RuntimeError("FakeProvider の応答が尽きました")
        return self._responses.pop(0)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            digest = hashlib.sha256(t.encode("utf-8")).digest()
            out.append([digest[i % len(digest)] / 255.0 for i in range(self._dim)])
        return out


def get_provider(name: str) -> Provider:
    if name == "fake":
        return FakeProvider()
    if name == "gemini":
        from vault_lint.llm.gemini import GeminiProvider
        return GeminiProvider()
    raise ConfigError(f"未知の provider です: {name}（gemini / fake）")
```

`src/vault_lint/llm/gemini.py`:
```python
from __future__ import annotations

import json
import os

from vault_lint.llm.provider import ConfigError


class GeminiProvider:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-2.5-flash",
        embed_model: str = "gemini-embedding-001",
    ) -> None:
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise ConfigError("環境変数 GEMINI_API_KEY が設定されていません")
        from google import genai  # 遅延importで、キー無しでも他機能を使えるようにする
        self._client = genai.Client(api_key=key)
        self._model = model
        self._embed_model = embed_model

    def generate(self, prompt: str, schema: dict) -> dict:
        resp = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config={"response_mime_type": "application/json", "response_schema": schema},
        )
        try:
            return json.loads(resp.text)
        except (TypeError, json.JSONDecodeError) as e:
            raise ValueError(f"Gemini の応答が JSON ではありません: {resp.text!r}") from e

    def embed(self, texts: list[str]) -> list[list[float]]:
        resp = self._client.models.embed_content(model=self._embed_model, contents=texts)
        return [list(e.values) for e in resp.embeddings]
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_provider.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/llm tests/test_provider.py
git commit -m "feat: LLM窓口（Provider・偽実装・Gemini）を追加"
```

---

### Task 8: 文の3分類（uncited / broken_citation / cited）

**Files:**
- Create: `src/vault_lint/lint/__init__.py`, `src/vault_lint/lint/citations.py`
- Test: `tests/test_lint_citations.py`

**Interfaces:**
- Consumes: `Vault`（Task 6）、`split_sentences`（Task 4）
- Produces: `classify_citations(vault: Vault, note: Note) -> list[LintFinding]` … 文ごとに1件。kind は `uncited` / `broken_citation` / `cited`。`broken_citation` の detail は理由（資料なし、段落なし）。`cited` の detail は `"<source_rel>#p<n>"`
  - 段階3で `cited` をさらに裏付けあり/なしに分けるが、段階1では `cited` のまま

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_lint_citations.py`:
```python
from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def test_classifies_summary_sentences():
    v = Vault(FIXTURE)
    note = v.read_note("20_summaries/機械学習の概要.md")
    findings = classify_citations(v, note)
    kinds = [(f.kind, f.line_no) for f in findings]
    assert kinds == [
        ("cited", 7),
        ("cited", 8),
        ("uncited", 8),
        ("broken_citation", 9),
        ("uncited", 10),
    ]
    broken = findings[3]
    assert "p9" in broken.detail
    assert broken.text == "強化学習は報酬で学ぶ。"
    assert findings[0].detail == "10_sources/機械学習.md#p1"


def test_missing_source_file_is_broken_citation(tmp_path: Path):
    (tmp_path / "20_summaries").mkdir()
    (tmp_path / "20_summaries" / "a.md").write_text("文。[[10_sources/ない#p1]]\n", encoding="utf-8")
    v = Vault(tmp_path)
    f = classify_citations(v, v.read_note("20_summaries/a.md"))
    assert f[0].kind == "broken_citation"
    assert "ない.md" in f[0].detail
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_lint_citations.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/lint/__init__.py` は空ファイル。

`src/vault_lint/lint/citations.py`:
```python
from __future__ import annotations

from vault_lint.models import LintFinding, Note
from vault_lint.vault.repo import Vault
from vault_lint.vault.sentences import split_sentences


def _check_citation(vault: Vault, source_rel: str, paragraph: int) -> str | None:
    """問題なければ None、問題があれば理由を返す。"""
    try:
        paragraphs = vault.source_paragraphs(source_rel)
    except FileNotFoundError:
        return f"資料が存在しません: {source_rel}"
    if not 1 <= paragraph <= len(paragraphs):
        return f"段落 p{paragraph} は存在しません（{source_rel} は {len(paragraphs)} 段落）"
    return None


def classify_citations(vault: Vault, note: Note) -> list[LintFinding]:
    findings: list[LintFinding] = []
    for s in split_sentences(note.body, note.body_offset):
        if not s.citations:
            findings.append(LintFinding("uncited", note.rel, s.line_no, s.text))
            continue
        problems = [
            reason
            for c in s.citations
            if (reason := _check_citation(vault, c.source_rel, c.paragraph)) is not None
        ]
        if problems:
            findings.append(LintFinding("broken_citation", note.rel, s.line_no, s.text, "; ".join(problems)))
        else:
            targets = ", ".join(f"{c.source_rel}#p{c.paragraph}" for c in s.citations)
            findings.append(LintFinding("cited", note.rel, s.line_no, s.text, targets))
    return findings
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_lint_citations.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/lint tests/test_lint_citations.py
git commit -m "feat: 文の出典3分類を追加"
```

---

### Task 9: 構造の簡易検出（孤立・切れたリンク・重複候補）

**Files:**
- Create: `src/vault_lint/lint/structure.py`
- Test: `tests/test_lint_structure.py`

**Interfaces:**
- Consumes: `Vault`（Task 6）、`extract_wikilinks`, `CITATION_RE`（Task 3）
- Produces: `check_structure(vault: Vault) -> list[LintFinding]`
  - `orphan`: LINT_FOLDERS のノートで、vault内のどのノート（自分以外）からもリンクされていないもの。line_no は 0
  - `broken_link`: 出典印以外の wikiリンクで、解決できないもの。line_no はリンクがある行
  - `duplicate`: タイトル（ファイル名の stem）と別名（frontmatter の `aliases`）を小文字化・空白除去で比べ、一致する2ノートの組。1組につき1件。detail は相手の rel。line_no は 0

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_lint_structure.py`:
```python
from pathlib import Path

from vault_lint.lint.structure import check_structure
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _by_kind(findings, kind):
    return [f for f in findings if f.kind == kind]


def test_orphans():
    f = check_structure(Vault(FIXTURE))
    assert sorted(x.note_rel for x in _by_kind(f, "orphan")) == [
        "40_concepts/Supervised Learning.md",
        "40_concepts/教師なし学習.md",
    ]


def test_broken_links_excludes_citations():
    f = _by_kind(check_structure(Vault(FIXTURE)), "broken_link")
    assert len(f) == 1
    assert f[0].note_rel == "20_summaries/機械学習の概要.md"
    assert f[0].line_no == 10
    assert "存在しない概念" in f[0].detail


def test_duplicate_by_alias():
    f = _by_kind(check_structure(Vault(FIXTURE)), "duplicate")
    assert len(f) == 1
    pair = {f[0].note_rel, f[0].detail}
    assert pair == {"40_concepts/教師あり学習.md", "40_concepts/Supervised Learning.md"}
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_lint_structure.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/lint/structure.py`:
```python
from __future__ import annotations

from itertools import combinations
from pathlib import Path

from vault_lint.models import LintFinding, Note
from vault_lint.vault.links import CITATION_RE, extract_wikilinks
from vault_lint.vault.repo import Vault


def _norm(s: str) -> str:
    return "".join(s.lower().split())


def _names(note: Note) -> set[str]:
    names = {_norm(Path(note.rel).stem)}
    aliases = note.frontmatter.get("aliases") or []
    if isinstance(aliases, str):
        aliases = [aliases]
    names.update(_norm(str(a)) for a in aliases)
    return names


def _find_orphans(vault: Vault, all_notes: list[Note]) -> list[LintFinding]:
    inlinks: dict[str, int] = {}
    for note in all_notes:
        for target in extract_wikilinks(note.body):
            rel = vault.resolve_link(target)
            if rel and rel != note.rel:
                inlinks[rel] = inlinks.get(rel, 0) + 1
    return [
        LintFinding("orphan", n.rel, 0, Path(n.rel).stem, "どのノートからもリンクされていません")
        for n in vault.iter_notes()
        if inlinks.get(n.rel, 0) == 0
    ]


def _find_broken_links(vault: Vault, notes: list[Note]) -> list[LintFinding]:
    findings = []
    for note in notes:
        for i, line in enumerate(note.body.split("\n")):
            without_citations = CITATION_RE.sub("", line)
            for target in extract_wikilinks(without_citations):
                if vault.resolve_link(target) is None:
                    findings.append(
                        LintFinding("broken_link", note.rel, note.body_offset + i, line.strip(), f"リンク先が見つかりません: {target}")
                    )
    return findings


def _find_duplicates(notes: list[Note]) -> list[LintFinding]:
    findings = []
    for a, b in combinations(notes, 2):
        shared = _names(a) & _names(b)
        if shared:
            findings.append(
                LintFinding("duplicate", a.rel, 0, ", ".join(sorted(shared)), b.rel)
            )
    return findings


def check_structure(vault: Vault) -> list[LintFinding]:
    all_notes = vault.iter_notes(folders=None)
    lint_notes = vault.iter_notes()
    return (
        _find_orphans(vault, all_notes)
        + _find_broken_links(vault, lint_notes)
        + _find_duplicates(lint_notes)
    )
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_lint_structure.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/lint/structure.py tests/test_lint_structure.py
git commit -m "feat: 孤立・切れたリンク・重複候補の検出を追加"
```

---

### Task 10: 報告の出力（Markdown と JSON）

**Files:**
- Create: `src/vault_lint/lint/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `LintResult`, `LintFinding`
- Produces:
  - `build_result(findings: list[LintFinding], date: str) -> LintResult` … counts を kind 別に集計
  - `render_markdown(result: LintResult) -> str`
  - `write_reports(result: LintResult, vault_root: Path, reports_dir: Path) -> tuple[Path, Path]` … `<vault>/90_system/lint_report.md` と `<reports_dir>/lint_<date>.json` を書き、その2パスを返す。`cited` は JSON には入れるが Markdown の一覧からは除く

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_report.py`:
```python
import json
from pathlib import Path

from vault_lint.lint.report import build_result, render_markdown, write_reports
from vault_lint.models import LintFinding


def _sample():
    return [
        LintFinding("uncited", "20_summaries/a.md", 8, "深層学習は普及した。"),
        LintFinding("broken_citation", "20_summaries/a.md", 9, "強化学習。", "段落 p9 は存在しません"),
        LintFinding("cited", "20_summaries/a.md", 7, "機械学習は。", "10_sources/x.md#p1"),
        LintFinding("orphan", "40_concepts/b.md", 0, "b", "どのノートからもリンクされていません"),
    ]


def test_build_result_counts_by_kind():
    r = build_result(_sample(), "2026-09-14")
    assert r.counts == {"uncited": 1, "broken_citation": 1, "cited": 1, "orphan": 1}


def test_render_markdown_lists_problems_but_not_cited():
    md = render_markdown(build_result(_sample(), "2026-09-14"))
    assert "# Lint Report 2026-09-14" in md
    assert "uncited: 1" in md
    assert "深層学習は普及した。" in md
    assert "機械学習は。" not in md
    assert "20_summaries/a.md:9" in md


def test_write_reports_creates_both_files(tmp_path: Path):
    vault = tmp_path / "vault"
    (vault / "90_system").mkdir(parents=True)
    md_path, json_path = write_reports(build_result(_sample(), "2026-09-14"), vault, tmp_path / "reports")
    assert md_path == vault / "90_system" / "lint_report.md"
    assert json_path == tmp_path / "reports" / "lint_2026-09-14.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["date"] == "2026-09-14"
    assert data["counts"]["cited"] == 1
    assert len(data["findings"]) == 4
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_report.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/lint/report.py`:
```python
from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from vault_lint.models import LintFinding, LintResult

_ORDER = ("uncited", "broken_citation", "broken_link", "orphan", "duplicate", "cited")
_LABEL = {
    "uncited": "出典印のない文",
    "broken_citation": "切れた出典",
    "broken_link": "切れたリンク",
    "orphan": "孤立ページ",
    "duplicate": "重複候補",
}


def build_result(findings: list[LintFinding], date: str) -> LintResult:
    counts = dict(Counter(f.kind for f in findings))
    return LintResult(date=date, findings=tuple(findings), counts=counts)


def render_markdown(result: LintResult) -> str:
    lines = [f"# Lint Report {result.date}", "", "## 件数", ""]
    for kind in _ORDER:
        lines.append(f"- {kind}: {result.counts.get(kind, 0)}")
    for kind in _ORDER:
        if kind == "cited":
            continue
        items = [f for f in result.findings if f.kind == kind]
        if not items:
            continue
        lines += ["", f"## {_LABEL[kind]}（{len(items)}）", ""]
        for f in items:
            where = f"{f.note_rel}:{f.line_no}" if f.line_no else f.note_rel
            detail = f"　{f.detail}" if f.detail else ""
            lines.append(f"- `{where}` {f.text}{detail}")
    return "\n".join(lines) + "\n"


def write_reports(result: LintResult, vault_root: Path, reports_dir: Path) -> tuple[Path, Path]:
    md_path = Path(vault_root) / "90_system" / "lint_report.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(render_markdown(result), encoding="utf-8")

    json_path = Path(reports_dir) / f"lint_{result.date}.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "date": result.date,
        "counts": result.counts,
        "findings": [asdict(f) for f in result.findings],
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return md_path, json_path
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest tests/test_report.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/vault_lint/lint/report.py tests/test_report.py
git commit -m "feat: lint 報告の Markdown と JSON 出力を追加"
```

---

### Task 11: lint 実行と CLI

**Files:**
- Create: `src/vault_lint/lint/runner.py`, `src/vault_lint/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `classify_citations`（Task 8）、`check_structure`（Task 9）、`build_result` / `write_reports`（Task 10）
- Produces:
  - `run_lint(vault_root: Path, reports_dir: Path, date: str | None = None) -> LintResult` … date 未指定なら今日
  - `main(argv: list[str] | None = None) -> int` … `vault-lint lint --vault PATH [--reports DIR] [--date YYYY-MM-DD]`。終了コードは、uncited / broken_citation / broken_link のいずれかが1件以上なら 1、それ以外 0。vault が無いなどの実行エラーは 2

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_cli.py`:
```python
import json
import shutil
from pathlib import Path

from vault_lint.cli import main
from vault_lint.lint.runner import run_lint

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


def _copy_vault(tmp_path: Path) -> Path:
    dst = tmp_path / "vault"
    shutil.copytree(FIXTURE, dst)
    return dst


def test_run_lint_on_fixture(tmp_path: Path):
    vault = _copy_vault(tmp_path)
    r = run_lint(vault, tmp_path / "reports", date="2026-09-14")
    assert r.counts["uncited"] == 2
    assert r.counts["broken_citation"] == 1
    assert r.counts["cited"] == 5
    assert r.counts["orphan"] == 2
    assert r.counts["broken_link"] == 1
    assert r.counts["duplicate"] == 1
    assert (vault / "90_system" / "lint_report.md").exists()
    assert (tmp_path / "reports" / "lint_2026-09-14.json").exists()


def test_cli_exit_code_and_output(tmp_path: Path, capsys):
    vault = _copy_vault(tmp_path)
    code = main(["lint", "--vault", str(vault), "--reports", str(tmp_path / "reports"), "--date", "2026-09-14"])
    out = capsys.readouterr().out
    assert code == 1
    assert "uncited: 2" in out
    data = json.loads((tmp_path / "reports" / "lint_2026-09-14.json").read_text(encoding="utf-8"))
    assert data["counts"]["uncited"] == 2


def test_cli_missing_vault_fails_clearly(tmp_path: Path, capsys):
    code = main(["lint", "--vault", str(tmp_path / "nope")])
    assert code == 2
    assert "vault が見つかりません" in capsys.readouterr().err
```

- [ ] **Step 2: 失敗を確認**

Run: `.venv/Scripts/python -m pytest tests/test_cli.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 実装**

`src/vault_lint/lint/runner.py`:
```python
from __future__ import annotations

from datetime import date as _date
from pathlib import Path

from vault_lint.lint.citations import classify_citations
from vault_lint.lint.report import build_result, write_reports
from vault_lint.lint.structure import check_structure
from vault_lint.models import LintResult
from vault_lint.vault.repo import Vault


def run_lint(vault_root: Path, reports_dir: Path, date: str | None = None) -> LintResult:
    vault = Vault(vault_root)
    findings = []
    for note in vault.iter_notes():
        findings.extend(classify_citations(vault, note))
    findings.extend(check_structure(vault))
    result = build_result(findings, date or _date.today().isoformat())
    write_reports(result, vault.root, Path(reports_dir))
    return result
```

`src/vault_lint/cli.py`:
```python
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from vault_lint.lint.runner import run_lint

_FAIL_KINDS = ("uncited", "broken_citation", "broken_link")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vault-lint", description="Obsidian Vault の健全性を点検する")
    sub = p.add_subparsers(dest="command", required=True)
    lint = sub.add_parser("lint", help="出典・構造の点検を実行する")
    lint.add_argument("--vault", required=True, type=Path, help="vault のルート")
    lint.add_argument("--reports", type=Path, default=Path("reports"), help="JSON 報告の出力先")
    lint.add_argument("--date", default=None, help="報告日 YYYY-MM-DD（既定は今日）")
    return p


def _cmd_lint(args: argparse.Namespace) -> int:
    result = run_lint(args.vault, args.reports, args.date)
    for kind in ("uncited", "broken_citation", "broken_link", "orphan", "duplicate", "cited"):
        print(f"{kind}: {result.counts.get(kind, 0)}")
    print(f"報告: {args.vault / '90_system' / 'lint_report.md'}")
    return 1 if any(result.counts.get(k, 0) for k in _FAIL_KINDS) else 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "lint":
            return _cmd_lint(args)
        return 2
    except (FileNotFoundError, PermissionError, ValueError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: 成功を確認**

Run: `.venv/Scripts/python -m pytest -v`
Expected: 全テスト passed

- [ ] **Step 5: 実物の vault で試す**

Run: `.venv/Scripts/python -m vault_lint.cli lint --vault "C:/Users/iku19/Claude/Projects/second-brain-vault"`
Expected: 件数が表示され、`second-brain-vault/90_system/lint_report.md` ができる。終了コードは内容次第（README系ページは uncited が多いはず）

- [ ] **Step 6: カバレッジ確認**

Run: `.venv/Scripts/python -m pytest --cov=vault_lint --cov-report=term-missing`
Expected: `gemini.py` を除き 80% 以上

- [ ] **Step 7: Commit**

```bash
git add src/vault_lint/lint/runner.py src/vault_lint/cli.py tests/test_cli.py
git commit -m "feat: lint 実行と CLI を追加"
```

---

## 段階1の完了条件

- `vault-lint lint --vault <固定vault>` が期待通りの件数を出す
- 実物の `second-brain-vault` に対しても落ちずに動く
- 全テストが通り、カバレッジ 80% 以上
- 次の計画（段階2: compile と承認フロー）に進める
