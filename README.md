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

## 編纂（compile）と承認フロー

`10_sources/` の資料からLLM（既定はGemini）を使ってページ案を生成し、人が内容を確認してから vault に書き込む機能。

### 全体の流れ

1. `vault-lint compile` — 変更・新規の資料から提案（proposal）を生成する。vault には**まだ何も書き込まない**
2. `vault-lint proposals` — 提案の一覧を見る
3. `vault-lint approve` / `vault-lint reject` — 提案を承認して vault に書き込む、または却下する
4. `vault-lint lint` — 書き込んだ内容を点検する

```bash
vault-lint compile --vault <vaultのパス> [--provider gemini|fake] [--proposals DIR] [--state PATH]
                    [--only 10_sources/x.md] [--force] [--env-file PATH]
vault-lint proposals [--proposals DIR] [--all]
vault-lint approve <id> --vault <vaultのパス> [--proposals DIR] [--state PATH] [--decisions PATH]
vault-lint reject <id> --reason "却下理由" [--proposals DIR] [--decisions PATH]
```

- `compile`
  - `--vault`: 対象vault（必須）
  - `--provider`: `gemini`（既定）または `fake`（テスト用）
  - `--proposals`: 提案の出力先（既定: `proposals`）
  - `--state`: 資料ハッシュの状態ファイル（既定: `reports/state.json`）。前回処理済みの資料はスキップする
  - `--only`: 指定した資料だけを対象にする（`--state` を無視する）。`--only` は `--force` より優先される。`10_sources/` 配下のパス（`..` を含まない）でなければエラーになる
  - `--force`: `--state` を無視して全資料を対象にする
  - `--env-file`: `.env` のパス（既定はカレントディレクトリの `.env`）
- `proposals`: 提案を一覧する。既定は `pending`（未処理）のみ、`--all` で承認・却下済みも表示する
- `approve <id>`: 提案を承認し、対象ページ・`90_system/index.md`・`90_system/log.md`・`--state`・`--decisions` を更新する。承認前に、提案作成後に元の資料またはページが変わっていないかを検証し、変わっていれば何も書き込まずエラーにする。ページ書き込みの途中で失敗した場合は、それまでに書き込んだページを元に戻してから終了する
- `reject <id> --reason "..."`: 提案を却下として記録する（vault へは何も書き込まない）

### 終了コード（compile / approve / reject）

| コード | 意味 |
|---|---|
| 0 | 正常終了（`compile` は資料の飛ばし（skip）が0件の場合） |
| 1 | `compile` で1件以上の資料が飛ばされた（LLM応答の検証失敗・提案ID衝突など） |
| 2 | 設定・参照の誤りなど、実行自体に失敗した（APIキー未設定、vault・提案が見つからない、承認済み提案への再承認など） |

### LLM応答の検証とリトライについて

`compile` は資料ごとに、次のいずれかで失敗した場合は1回再試行する（合計2回まで試みる）。

- LLMの応答が壊れている（JSONでない、出典段落の番号が範囲外、文に改行やMarkdown記法・wikilinkが混ざっている、1文になっていない、1回の応答内で複数ページが同じファイル名になる、など）
- Gemini API呼び出しそのものの失敗（ネットワーク断・レート制限など）。この場合もトレースバックではなく `Gemini API 呼び出しに失敗しました: <例外名>: <内容>` という形のエラーメッセージになる

1回再試行してもなお失敗すれば、その資料をスキップして次に進む（`compile` の終了コードは1になる）。

一方、提案IDの衝突（同じ秒に同じ資料を2回 `compile` した場合など）は再試行の対象ではなく、即座に理由を添えてその資料をスキップする（「1秒待って再実行してください」というメッセージになる）。

### APIキーの設定

Gemini を使うには `GEMINI_API_KEY`（または `GOOGLE_API_KEY`）を環境変数か `.env` ファイルで設定する。

```bash
.venv/Scripts/python -m pip install -e ".[gemini]"
```

```
# .env
GEMINI_API_KEY=xxxxxxxx
```

`--env-file` を指定しない場合はカレントディレクトリの `.env` を（存在すれば）自動で読み込む。すでに環境変数が設定されている場合、`.env` の値でそれを上書きしない。

## 評価（eval）

`lint --verify` の照合精度（embedding / llm / both）を、正解データを使って計測する。

1. `vault-lint eval fetch --category <カテゴリ名> --limit <件数> --out data/eval/vault` … Wikipedia から記事を取得して `10_sources/` に書き込む
2. `vault-lint compile --vault data/eval/vault ...` → `vault-lint approve <id> --vault data/eval/vault ...` … 取得した資料から要約（`20_summaries/`）を作る
3. `vault-lint eval candidates --vault data/eval/vault --out data/eval/labels.jsonl` … 出典印付きの文から正解候補（`supported`）を抽出する
4. `vault-lint eval perturb --vault data/eval/vault --labels data/eval/labels.jsonl [--seed 1] [--ratio 1.0]` … 一部の候補に摂動（段落ずらし・数値変更・別文への差し替え）を加え、`unsupported` 行として追加する
5. 追加された行を人手で確認し、正しく判定できていれば `labels.jsonl` の各行の `human_checked` を `true` にする
6. `vault-lint eval run --vault data/eval/vault --labels data/eval/labels.jsonl [--methods embedding,llm,both] [--seed 1] [--provider gemini|fake] [--out reports]` … 正解データを tune/test に分割し、embedding 方式は tune で閾値を選び、test で precision / recall / F1 / LLM 呼び出し回数などを `reports/eval_<date>.md` と `.json` に書き出す

### ライセンス表記

本リポジトリの `data/eval/` に含まれる Wikipedia 由来の資料は CC BY-SA 4.0 です。各ファイルの frontmatter に出典 URL があります。

## 画面（Streamlit）

lint / eval の報告や提案を、コマンドラインの代わりに画面で確認・操作できる。

```bash
.venv/Scripts/python -m pip install -e ".[ui]"
vault-lint ui --vault <path> [--reports DIR] [--proposals DIR] [--state FILE] [--decisions FILE] [--port 8501]
```

ブラウザで `http://localhost:8501` が開き、4つのタブが表示される。

- **推移**: lint 報告の `uncited` / `unsupported` / `broken_citation` / `verify_error` の件数を日付ごとに折れ線で表示する
- **警告**: 最新の lint 報告の指摘を種別・ノート名で絞り込んで一覧できる。各行を開くと detail と、出典があれば出典段落の本文が並ぶ
- **提案**: 保留中の提案を一覧し、各ページの内容を確認できる。「承認」ボタンで vault に書き込み、理由を添えて「却下」ボタンで却下できる（コマンドラインの `approve` / `reject` と同じ処理）
- **評価**: 最新の eval 報告の方式ごとの指標（precision / recall / F1 / 呼び出し回数など）を表で確認できる

`streamlit` がインストールされていない環境で `vault-lint ui` を実行するとエラーになる（`pip install -e ".[ui]"` を促すメッセージが出る）。

## 開発

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest -q
```

カバレッジは `pytest.ini_options` の `addopts` で `--cov=vault_lint --cov-fail-under=80` を強制している（LLM実装ファイル `llm/gemini.py` と画面本体 `ui/app.py` はカバレッジ集計から除外）。

## ロードマップ

lint（本ツール）はvault-lintの一部。compile（要約生成）・eval（精度評価）・承認フロー・Streamlit画面など今後の計画は設計書を参照: `docs/superpowers/specs/2026-09-14-vault-lint-design.md`
