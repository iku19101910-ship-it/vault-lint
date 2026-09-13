# vault-lint

Obsidian Vault（`20_summaries` / `30_entities` / `40_concepts` のノート）を点検し、出典に裏付けられていない文・切れたリンク・孤立ページ・重複候補などを検出するツール。

設計書: `docs/superpowers/specs/2026-09-14-vault-lint-design.md`

## できること

- ノート本文を文単位に分割し、各文を3分類する
  - **uncited**: 出典印のない文
  - **broken_citation**: 出典印はあるが、指す段落が存在しない
  - **cited**: 出典印があり、指す段落が存在する
- 構造チェック
  - **broken_link**: `[[...]]` リンク先が見つからない
  - **ambiguous_link**: リンク先の候補が複数あり一意に決まらない（同じファイル名が複数フォルダにある場合など）
  - **orphan**: どのノートからもリンクされていない孤立ページ
  - **duplicate**: タイトルまたは別名（alias）が一致する重複候補（`readme` / `index` / `moc` は対象外）
  - **parse_error**: frontmatterが壊れているなど、読み込めなかったノート
- 結果を `90_system/lint_report.md`（人が読む一覧）と `reports/lint_<日付>.json`（画面・評価用）に出力する

## インストール

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
```

Gemini連携（compile等、将来の機能）を使う場合のみ追加でインストールする:

```bash
.venv/Scripts/python -m pip install -e ".[gemini]"
```

## 使い方

```bash
vault-lint lint --vault <vaultのパス> [--reports DIR] [--date YYYY-MM-DD]
```

- `--vault`: 点検対象のvaultルート（必須）
- `--reports`: JSON報告の出力先ディレクトリ（既定: `reports`）
- `--date`: 報告日 `YYYY-MM-DD`（既定: 実行日。形式が不正だと即座に終了する）

### 終了コード

| コード | 意味 |
|---|---|
| 0 | 問題なし（uncited / broken_citation / broken_link / ambiguous_link / parse_error がいずれも0件） |
| 1 | 上記のいずれかが1件以上ある（orphan / duplicate / cited だけでは失敗しない） |
| 2 | vaultが見つからない、引数が不正など、実行自体に失敗した |

## 出典印の形式

要約・概念ページの各文の末尾に、資料の段落を指す印を付ける。

```
[[10_sources/<ファイル名>#p<段落番号>]]
```

別名（エイリアス）付きの表記 `[[10_sources/<ファイル名>#p<段落番号>|表示名]]` も出典印として認識する。

### 段落番号の付け方

- `10_sources/` の資料本文（frontmatterを除く）を**空行区切りのブロック**に分け、出現順に1始まりの番号を振る（`#p1`, `#p2`, ...）
- 見出しのみのブロック（`#` 〜 `######` の直後が空白/行末の行だけで構成されるブロック）は番号を振らずに読み飛ばす
- フェンス付きコードブロック（\`\`\` で開始・終了する範囲）は、内部に空行を含んでいても**1つの不可分なブロック**として扱う

資料は読み取り専用（`10_sources/` への書き込みはコードで禁止）なので、一度振られた段落番号は安定する。

## 出力サンプル（`90_system/lint_report.md`）

```markdown
# Lint Report 2026-09-14

## 件数

- uncited: 2
- broken_citation: 1
- broken_link: 1
- ambiguous_link: 0
- orphan: 2
- duplicate: 1
- parse_error: 0
- cited: 5

## 出典印のない文（2）

- `20_summaries/機械学習の概要.md:8` 深層学習は2010年代に普及した。

## 切れた出典（1）

- `20_summaries/機械学習の概要.md:9` 強化学習は報酬で学ぶ。　段落 p9 は存在しません（10_sources/機械学習.md は 3 段落）

## 切れたリンク（1）

- `20_summaries/機械学習の概要.md:10` 関連: [[40_concepts/教師あり学習]] と [[40_concepts/存在しない概念]]　リンク先が見つかりません: 40_concepts/存在しない概念

## 孤立ページ（2）

- `40_concepts/Supervised Learning.md` Supervised Learning　どのノートからもリンクされていません

## 重複候補（1）

- `40_concepts/Supervised Learning.md` supervisedlearning　40_concepts/教師あり学習.md
```

`reports/lint_<日付>.json` には同じ結果が `{"schema": 1, "vault": "...", "date": "...", "counts": {...}, "findings": [...]}` の形で入る。`findings` の各要素には `kind` / `note_rel` / `line_no` / `text` / `detail` / `citations` を含む。

## 開発

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest -q
```

カバレッジは `pytest.ini_options` の `addopts` で `--cov=vault_lint --cov-fail-under=80` を強制している（LLM実装ファイル `llm/gemini.py` はカバレッジ集計から除外）。

## ロードマップ

lint（本ツール）はvault-lintの一部。compile（要約生成）・eval（精度評価）・承認フロー・Streamlit画面など今後の計画は設計書を参照: `docs/superpowers/specs/2026-09-14-vault-lint-design.md`
