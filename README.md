# vault-lint

Obsidian Vault（`20_summaries` / `30_entities` / `40_concepts` のノート）を点検し、出典に裏付けられていない文・切れたリンク・孤立ページ・重複候補などを検出するツール。

設計書: `docs/superpowers/specs/2026-09-14-vault-lint-design.md`

## できること

- ノート本文を文単位に分割し、各文を分類する
  - **uncited**: 出典印のない文
  - **broken_citation**: 出典印はあるが、指す段落が存在しない
  - **cited**: 出典印があり、指す段落が存在する（`--verify none` のとき、または照合対象外のとき）
  - **supported**: 出典印の段落で裏付けられると照合された文（`--verify embedding|llm|both` のとき）
  - **unsupported**: 出典印の段落で裏付けられないと照合された文
  - **verify_error**: 照合中にエラーが発生した文（レート制限・APIキー不正など。原因は `detail` に入るが、鍵の値などの秘匿情報は伏字にする）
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
                 [--verify none|embedding|llm|both] [--threshold 0.75]
                 [--provider gemini|fake] [--env-file PATH]
```

- `--vault`: 点検対象のvaultルート（必須）
- `--reports`: JSON報告の出力先ディレクトリ（既定: `reports`）
- `--date`: 報告日 `YYYY-MM-DD`（既定: 実行日。形式が不正だと即座に終了する）
- `--verify`: 出典印がある文（`cited`）をさらに裏付け照合するかどうか（既定: `none` = 照合しない）
  - `embedding`: 文と段落の埋め込みコサイン類似度が `--threshold` 以上なら `supported`
  - `llm`: LLMに yes/no/partial で判定させる（`partial` は lint では `supported` 扱い）
  - `both`: まず embedding で判定し、閾値未満のものだけLLMに回す（費用削減）
- `--threshold`: embedding 方式の閾値（既定: `0.75`）
- `--provider`: `--verify` が `none` 以外のときに使うプロバイダ。`gemini`（既定）または `fake`（テスト用）
- `--env-file`: `.env` のパス（既定はカレントディレクトリの `.env`）。`--verify` を使うときだけ読み込む
- 照合結果は `<reports>/embed_cache.sqlite`（embedding の埋め込みキャッシュ）と `<reports>/verdict_cache.sqlite`（LLM判定のキャッシュ。同じ文・段落・モデルの組み合わせは2回目以降API呼び出しを省略する）に保存される

### 終了コード

| コード | 意味 |
|---|---|
| 0 | 問題なし（uncited / unsupported / broken_citation / broken_link / ambiguous_link / verify_error / parse_error がいずれも0件） |
| 1 | 上記のいずれかが1件以上ある（orphan / duplicate / cited / supported だけでは失敗しない） |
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

`reports/lint_<日付>.json` には同じ結果が `{"schema": 1, "vault": "...", "date": "...", "counts": {...}, "findings": [...], "verify": {...}}` の形で入る。`findings` の各要素には `kind` / `note_rel` / `line_no` / `text` / `detail` / `citations` に加え、照合を行った場合は `score`（embedding のコサイン類似度。LLMのみで判定した場合は `null`）を含む。`verify` には `{"method": ..., "threshold": ..., "checked": ..., "llm_calls": ..., "embed_misses": ..., "errors": ...}` が入る（`--verify none` のときは `checked: 0` など全て0）。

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


### モデルの切り替え

既定は生成 `gemini-3.6-flash`、埋め込み `gemini-embedding-001` です。無料枠の日次上限を避けたいときは環境変数で切り替えられます（`.env` に書いても可）。

    VAULT_LINT_MODEL=gemini-3.5-flash-lite
    VAULT_LINT_EMBED_MODEL=gemini-embedding-001

## 評価（eval）

`lint --verify` の照合精度（embedding / llm / both）を、正解データを使って計測する。

1. `vault-lint eval fetch --category <カテゴリ名> --limit <件数> --out data/eval/vault` … Wikipedia から記事を取得して `10_sources/` に書き込む（短すぎる記事・既存ファイル・ファイル名衝突はそれぞれ件数だけ表示してスキップする）
2. `vault-lint compile --vault data/eval/vault ...` → `vault-lint approve <id> --vault data/eval/vault ...` … 取得した資料から要約（`20_summaries/`）を作る
3. `vault-lint eval candidates --vault data/eval/vault --out data/eval/labels.jsonl` … 出典印付きの文から正解候補（`supported`）を抽出する
4. `vault-lint eval perturb --vault data/eval/vault --labels data/eval/labels.jsonl [--seed 1] [--ratio 1.0]` … 一部の候補に摂動（段落ずらし・数値変更・別文への差し替え）を加え、`unsupported` 行として追加する。フォールバック順は `shift_paragraph` → `swap_number` → `swap_sentence`
5. original 行・perturbed 行それぞれ50件（計100件）を人手で確認し、誤りがあれば `label` を直し、見た行は `labels.jsonl` の `human_checked` を `true` にする
6. `vault-lint eval run --vault data/eval/vault --labels data/eval/labels.jsonl [--methods embedding,llm,both] [--seed 1] [--provider gemini|fake] [--out reports]` … 正解データを **ペア単位**（元の文とその摂動twinが同じ半分に入るよう）で tune/test に分割し、embedding 方式は tune のみで閾値を選び、test で precision / recall / F1 / LLM 呼び出し回数などを `reports/eval_<date>.md` と `.json` に書き出す

### 数値を読むときの注意（正直な前提）

- **正例（unsupported）は合成データ**: 実際の「裏付けのない文」ではなく、機械的に作った摂動（段落ずらし・数値変更・別文への差し替え）を unsupported の正解としている。実運用でのすり抜け方とは性質が異なりうる
- **クラスバランスは人為的**: `--ratio` で正例の割合を決めており、実際のvaultでの unsupported の出現率を反映しない。報告には tune/test それぞれの `class_balance`（supported/unsupported件数）を載せる
- **摂動種別ごとの再現率に差がある**: `swap_sentence`（全く別の文に差し替え）は埋め込み・LLMどちらでも見分けやすい「簡単な」ケース、`swap_number`（数値だけ書き換え）は文面がほぼ同じままなので埋め込み類似度では特に見分けにくい「難しい」ケース。報告の「摂動種別ごとの再現率」は `kind=recall (n=件数)` の形式で、種別ごとに載せる
- **`both` は embedding でチューニングした閾値を使う**: tune データで最良のF1を出す閾値を選ぶため、test データの分布が大きく異なると最適とは限らない
- **`partial` の扱いはlintとevalで異なる**: LLMが `partial`（一部だけ裏付けあり）と判定した場合、lint では `supported` 扱いにする（過検出を避ける）が、eval の精度計測では `unsupported` 扱いにする（厳しめに見積もる）。報告には方式ごとの `partial` 件数も載せる
- **分割はペア単位でグループ化**: 元の文とその摂動 twin が tune/test の異なる側に分かれると、片方の文を学習・調整に使ってもう片方をテストに使うのと同じ情報漏洩になる。`split_rows` は基底ID（`-p` を除いたID）でグループ化し、重複行（`(text, source_rel, paragraph)` が一致するもの。先勝ち）を除いてから分割する
- **報告には n / seed / モデル / エラー数を必ず記録する**: `reports/eval_<date>.json` に `seed` / `provider` / `model` / `embed_model` / `labels_path` / `labels_sha256` / `class_balance` を、各方式の結果に `errors`（照合に失敗して集計から除外した件数）と `partial_count` を含める。エラー件数が `max(2, テスト件数の2%)` を超えた方式は、そこまでの結果を（`aborted: true` を付けて）報告した上で実行を打ち切る
- **人手確認の件数を明記する**: original/perturbed それぞれ何件を人手確認し、何件を訂正したかを下の表とあわせて記載する

### ライセンス表記

本リポジトリの `data/eval/` に含まれる Wikipedia 由来の資料、および評価用vaultの要約（`20_summaries/`）は CC BY-SA 4.0 の元記事から作成した派生物です。各ソースファイルの frontmatter に出典 URL があります。

### 評価結果（2026-09-14、日本語Wikipedia「機械学習」カテゴリ）

データの作り方: `eval fetch` で92本を取得し、`compile`（Gemini 3.5 Flash-Lite）→ `approve` で要約91本・出典付きの文1,000件を作成。そこから正解候補953件を抽出し、同数の摂動行を生成（`data/eval/labels.jsonl`、1,906行）。評価には原文200件とその摂動twin200件の計400行（`data/eval/labels_eval.jsonl`）を使い、ペア単位で tune 199 / test 200 に分割した。

| method | threshold | precision | recall | F1 | accuracy | LLM calls | errors | partial |
|---|---|---|---|---|---|---|---|---|
| embedding | 0.70 | 0.950 | 0.752 | 0.840 | 0.855 | 0 | 0 | 0 |
| llm | — | 0.951 | 0.960 | 0.956 | 0.955 | 200 | 0 | 9 |
| both | 0.70 | 0.987 | 0.752 | 0.854 | 0.870 | 0（判定キャッシュ利用） | 0 | 3 |

摂動種別ごとの再現率（test 内の件数）:

| 摂動 | n | embedding | llm | both |
|---|---|---|---|---|
| shift_paragraph（段落ずらし） | 63 | 0.73 | 0.94 | 0.73 |
| swap_number（数値だけ変更） | 9 | 0.11 | 0.89 | 0.11 |
| swap_sentence（別資料の文に差し替え） | 28 | 1.00 | 1.00 | 1.00 |

- n(tune) = 199, n(test) = 200, seed = 1, model = gemini-3.5-flash-lite, embed_model = gemini-embedding-001。クラスバランスは test で supported 99 / unsupported 101
- 人手確認: original 50件（訂正 4件: 引用段落にない主張を含んでいた）/ perturbed 50件（訂正 1件: 段落をずらしても実際には裏付けられていた）。確認ログは `docs/eval/human_check_log.md`
- 報告の原本は `docs/eval/eval_2026-09-14.md` / `.json`

**読み方**

- 埋め込み類似度だけでも「別資料の文への差し替え」は全件見つかるが、「数値だけ書き換え」はほぼ見つけられない（再現率 0.11）。文面がほとんど同じままなので、類似度が下がらないため。
- LLM判定はそこを補い（0.89）、全体の再現率を 0.75 → 0.96 に上げる。代わりに test 200件すべてでLLMを呼ぶ。
- `both` は類似度が閾値未満のものだけLLMに回す設計だが、今回は閾値を上回った偽陰性（見逃し）が多く、再現率は embedding と同じ 0.75 に留まった。精度は 0.987 と最も高い。「LLM呼び出しを減らしつつ見逃しも減らす」には、閾値を再現率寄りに動かすか、数値を含む文だけ必ずLLMに回すなどの改善が次の課題。
- 上の「数値を読むときの注意」の通り、正例は合成データで、swap_sentence は簡単な部類、swap_number は難しい部類に偏りがある。実運用での成績を保証する数字ではない。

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

![推移タブ](docs/images/ui-trend.png)

![警告タブ: 該当文と出典段落を並べて表示](docs/images/ui-findings.png)

![提案タブ: 承認前後の差分表示](docs/images/ui-proposals.png)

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
