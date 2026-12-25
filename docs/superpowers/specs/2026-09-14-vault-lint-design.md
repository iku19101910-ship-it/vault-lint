# vault-lint 設計書

作成日: 2026-09-14
状態: 承認待ち（エラー処理・テスト方針のみ未確認）

## 1. 目的

Obsidian Vault（`second-brain-vault`）を対象に、Karpathyの「LLM Wiki」パターンの
取り込み・編纂・点検を自動化し、特に **根拠のない文の検出** を数値で評価できる形で実装する。

既存パターンの未解決問題を1つ選び、指標を定義して改善することを最終目標とする。

## 2. スコープ

### 含む（v1、目安1か月）

- compile: 新規資料から要約・人物・概念ページを出典印付きで生成し、提案として出す
- lint: 根拠なし文の検出（本命）、孤立ページ・切れたリンク・重複候補の簡易検出
- eval: 日本語Wikipedia機械学習分野で作った正解データに対する3方式の精度比較
- 承認フロー: 提案をCLIまたはStreamlit画面で採択・却下し、記録を残す
- Streamlit画面: 健全性の推移、警告一覧、提案の承認

### 含まない（v1では作らない）

- 矛盾の検出、陳腐化の検出（v2で簡易版を足す）
- Ollamaなどローカルモデルの実装（窓口だけ用意する）
- Obsidianプラグイン化
- Web記事・RSS・X・YouTubeの取り込み口
- 複数AIの同時編集の調停

## 3. 決定事項

| 論点 | 決定 | 理由 |
|---|---|---|
| データ | 公開データ（日本語Wikipedia機械学習分野）で開発・評価し、実運用は自分のvault | リポジトリを公開でき、自分用にも回る |
| LLM | 窓口を1ファイルに集約。実装はGeminiのみ、Ollamaは後回し | 抽象化は半日で済む。Ollamaの実装はv1の範囲に含めない |
| 形 | Python製CLI + Streamlit画面。vaultはファイルが更新されるだけ | DSライブラリが使え、既存のRAGデモと同構成 |
| 本命機能 | 根拠なし文の検出 | 正解データを作りやすく、精度・再現率で語れる |
| 検出方式 | 編纂時に出典印を強制し、点検時は印の有無と印の先との照合を両方行う | 速さと正確さの両取り。3分類が評価実験になる |

## 4. 全体構成

リポジトリ: `C:/Users/iku19/Claude/Projects/vault-lint`（vault本体とは別）
vaultはアプリの入力と出力の置き場であり、アプリの状態はvaultに書かない。

```
vault-lint/
  src/vault_lint/
    vault/        Markdown読み書き、frontmatter・wikiリンク・出典印の解析
    llm/          LLMと埋め込みの窓口（provider.py に抽象、gemini.py に実装）
    compile/      資料→提案ページ生成
    lint/         根拠なし文検出、孤立・切れリンク・重複候補
    eval/         正解データとの突き合わせ、指標計算
    cli.py        vault-lint compile / lint / eval / approve
  app/            Streamlit画面
  data/eval/      Wikipedia原資料、正解データ
  reports/        lint結果JSON、承認記録
  tests/
  docs/
```

### 4.1 vault層

- 対象フォルダ: `00_inbox`, `10_sources`（読み取り専用）, `20_summaries`, `30_entities`, `40_concepts`, `90_system`
- frontmatterは既存schema（type / status / created / updated / sources / tags）に従う
- **出典印の形式**: 文末に `[[10_sources/<ファイル名>#p<段落番号>]]`。段落番号は資料を空行で分割した順番で、資料が読み取り専用なので安定する
- 書き込みは常に「提案→承認→反映」。10_sourcesには書かない
- **段落番号の付け方**: frontmatterを除いた本文を空行区切りのブロックに分ける。見出しのみのブロック（`#{1,6}` の直後が空白/行末）は番号を振らずに読み飛ばす。フェンス付きコードブロック（\`\`\` で開始・終了）は内部に空行を含んでいても1つの不可分なブロックとして扱う（内部の空行では分割しない）。番号は1始まりの連番。

### 4.2 LLM層

- `provider.py`: `generate(prompt, schema) -> dict` と `embed(texts) -> list[vector]` の2つだけを公開
- `gemini.py`: 上記の実装。APIキーは環境変数 `GEMINI_API_KEY` から読む。起動時に未設定なら明示的に失敗する
- 構造化出力はJSONスキーマで受け、検証してから使う
- 埋め込みは sqlite（`reports/embed_cache.sqlite`）にキャッシュし、同じ文を二度計算しない。Chroma は使わない（依存を増やさず決定的にするため）

### 4.3 compile

1. `10_sources` のみを走査し、ファイルのハッシュを `reports/state.json` と比べて差分を出す。`00_inbox` はcompileの対象にはならず、未処理（そのままの）ファイル数を注意喚起として報告するだけにとどめる。inboxのメモは、人が `10_sources` に移動して初めて資料として扱われる
2. 資料を空行で段落に分割し、`#p1, #p2, ...` を振る
3. LLMに資料本文（段落番号付き）と既存ページの一覧（タイトルと別名）を渡し、次を返させる
   - 要約ページ（各文に出典印）
   - 人物・概念の候補（既存と一致するものは追記案、新規は新規ページ案）
   - 各ページの別名（日英両方）
4. 結果を `proposals/<日時>_<資料名>/` に置く。承認されるまでvaultには書かない
5. 承認時に vault へ書き込み、`90_system/log.md` と `90_system/index.md` を更新する

### 4.4 lint（根拠なし文の検出）

対象: `20_summaries`, `30_entities`, `40_concepts` の全ページ

1. 各ページ本文を文に分割する（日本語の句点、英語のピリオド、改行）。見出し・箇条書きの記号・frontmatterは除く
2. 各文を3分類する
   - **印なし**: 出典印がない
   - **印あり・裏付けなし**: 印の先の段落と照合して裏付けられない
   - **印あり・裏付けあり**
3. 照合は2段階
   - 埋め込み類似度: 文と段落のコサイン類似度。閾値は評価で決める
   - LLM判定: 「この文はこの段落で裏付けられるか」を yes / no / partial で返させる
   - 方式は `--verify embedding | llm | both` で切り替え可能。`both` は類似度が低いものだけLLMに回す（費用削減）
4. 簡易検出: 孤立ページ（入リンク0）、切れたリンク、タイトルまたは別名が近い重複候補
5. 出力
   - `90_system/lint_report.md`: 人が読む一覧（ページ別、文別、理由）
   - `reports/lint_<日付>.json`: 画面と評価用。件数、分類、ページ、行番号、スコアを含む

### 4.5 eval

1. 評価用vault（例: `data/eval/vault/`）の `10_sources/` に日本語Wikipedia機械学習分野の記事（100本前後）を置く。取得はWikipedia APIで行い、ライセンス（CC BY-SA）をREADMEに明記する
2. compileで要約ページを生成する
3. 生成文から数百文を抜き、`data/eval/labels.jsonl` に人手ラベル（supported / unsupported）を付ける
4. 「わざと間違えた文」を作る: 出典印を別の段落に差し替える、数値や固有名詞を書き換える。これらは unsupported の正解になる
5. `vault-lint eval` で3方式（embedding / llm / both）の精度・再現率・F1と、費用（LLM呼び出し回数）を出し、`reports/eval_<日付>.md` に書く。READMEに転記する

### 4.6 承認フローと記録

- `vault-lint approve <提案ID>` / `reject <提案ID> --reason ...`
- Streamlit画面からも同じ操作ができる
- 記録は `reports/decisions.jsonl` に1行1件（提案ID、種別、採択/却下、理由、日時）
- この記録は将来、提案の精度改善の教師データにする（v1では貯めるだけ）

### 4.7 Streamlit画面

- 健全性の推移: 日付別の「印なし」「裏付けなし」件数の折れ線
- 警告一覧: 分類・ページで絞り込み、該当文と出典段落を並べて表示
- 提案一覧: 差分を表示して採択・却下

## 5. エラー処理

- APIキー未設定、Gemini応答の形式不正、レート制限は、原因を明示して終了する。黙って空結果にしない
- LLM出力はJSONスキーマで検証し、不正なら1回だけ再試行、それでも駄目なら該当資料をスキップして報告に残す
- 出典印の宛先が存在しない場合は「切れた出典」として lint の警告にする（裏付けなしとは区別する）
- vaultへの書き込みは承認時のみ。書き込み前に対象ファイルの現在のハッシュが提案作成時と一致することを確認し、変わっていれば中断する
- 10_sources への書き込みはコードで禁止する（パス検査）

## 6. テスト方針

- 単体テスト（pytest）: vault層の解析（frontmatter、wikiリンク、出典印、文分割、段落番号）、lint の3分類ロジック、eval の指標計算。LLM層は偽の provider に差し替える
- 結合テスト: 小さな固定vault（`tests/fixtures/vault/`）に対して compile → approve → lint を通し、出力ファイルの形を検証する
- 評価データそのものが lint の受け入れテストになる。F1 の目標値は正解データを作ってから決める
- カバレッジ目標 80%（LLM実装ファイルは除外）

## 7. 進め方（段階）

1. vault層 + LLM窓口 + lint の「印なし」検出のみ。固定vaultで動く
2. compile と承認フロー。自分のvaultに資料を1件入れて通す
3. Wikipedia取り込みと正解データ作成、embedding / llm / both の照合と eval
4. Streamlit画面、README（評価結果、使い方、ライセンス）
5. 余裕があれば: 矛盾・陳腐化の簡易版、Ollama実装、Geminiとの比較

## 8. 未決事項

- 文分割の細かい規則（箇条書き内の複数文の扱い）は実装時に固定vaultで決める
- 埋め込み類似度の閾値は eval で決める
- 正解データの件数（最低300文を目標）
