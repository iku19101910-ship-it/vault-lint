---
type: source
status: reviewed
created: 2026-09-14
updated: 2026-09-14
sources: []
tags: [wikipedia, 機械学習]
source_url: https://ja.wikipedia.org/wiki/Reflection_AI
license: CC BY-SA 4.0
retrieved: 2026-09-14
---
# Reflection AI

Reflection AI（リフレクション・エーアイ）は、アメリカ合衆国ニューヨーク州ブルックリンに本社を置く人工知能スタートアップ企業である。2024年3月に、元Google DeepMind研究者のミシャ・ラスキン（Misha Laskin）とイオアニス・アントノグル（Ioannis Antonoglou）によって設立された。同社は「フロンティア・オープン・インテリジェンス（frontier open intelligence）」の開発を掲げ、大規模言語モデル（LLM）と強化学習（RL）を組み合わせた自律型AIエージェントの構築を目指している。
2025年3月にステルス期間を経て公式発表され、同月に1億3000万ドルの資金調達を完了。同年10月には評価額80億ドルで20億ドルの追加調達を行い、2026年3月時点でさらに大規模な調達交渉が続いている。


## 概要

Reflection AIの中核的なビジョンは、超知能的な自律型システム（superintelligent autonomous systems）を構築することであり、その第一歩として自律型コーディングエージェントの開発に注力している。創業者たちは、DeepMindにおけるAlphaGoやGeminiの開発経験を土台に、LLMの汎用性と強化学習の能力を統合することが超知能への道であると主張する。
ビジネスモデルは、モデルの重み（weights）を研究者向けに無償公開する一方、トレーニングデータや完全なトレーニングパイプラインは非公開とする「オープンアクセス型」をとる。MetaのLlamaやMistral AIに近い戦略であり、収益は大企業によるモデル活用や各国政府のソブリンAI構築プロジェクトから得ることを想定している。


## 設立の経緯



### 創業者の経歴

ミシャ・ラスキン（w:Misha Laskin、CEO）はロシア生まれで、イスラエルを経て9歳の時にアメリカへ移住した。イェール大学で物理学・文学の学士号を取得後、シカゴ大学で理論多体量子物理学の博士号（Ph.D.）を取得した。2016年のAlphaGo論文に触れたことを機に人工知能研究へ転向し、UCバークレーにてピーター・アベール（Pieter Abbeel）教授の下でポスドク研究員として深層強化学習を研究した。その後Google DeepMindにスタッフリサーチサイエンティストとして参加し、Gemini 1および1.5の報酬モデリングを主導した。
イオアニス・アントノグル（Ioannis Antonoglou、CTO）はギリシャのテッサロニキ出身で、アリストテレス大学テッサロニキ校で学士課程を修了後、エディンバラ大学で人工知能を専攻した。2012年末にDeepMindの25番目の社員（研究者としては6番目）として入社し、12年以上にわたって同社の中核的なAI研究に従事した。DeepMind在籍中の主な業績は以下の通りである。

Deep Q-Network（DQN）：ピクセル入力から直接Atariゲームを習得した深層強化学習の初期エージェント
AlphaGo：2016年に囲碁世界チャンピオンのイ・セドルを破った初のAIシステム。コア・アーキテクトの一人として貢献
AlphaZero：囲碁・チェス・将棋を人間のデータなしに自己対戦のみで習得したシステム
MuZero：ゲームルールを与えられずとも計画・プレイを学習したシステム
Gemini：RLHF（人間のフィードバックによる強化学習）チームを率い、GoogleのフラッグシップLLMのアラインメントに貢献


### 設立の動機

ラスキンとアントノグルは、LLMが「広さの問題（breadth problem）」は解決しているが「深さの問題（depth problem）」を解決していないと認識していた。すなわち、現在のLLMは詩を書き、コードをデバッグし、法律文書を作成できるほど幅広い能力を持つ一方、複雑な多段階タスクを精度と信頼性を持って実行する能力においては依然として限界があるとした。
2024年3月、両者はDeepMindを退職してReflection AIを共同創業した。「LLMの汎用性と強化学習の能力、この二つの研究の流れが超知能を構築するための二大要素である」というのが彼らの核心的な確信である。


## 製品・技術



### Asimov

Reflection AIの主力製品はAsimov（アシモフ）と呼ばれるコードリサーチエージェントである。2025年7月に限定公開（ウェイトリスト制）が開始された。
Asimovはコードを新たに生成することよりも、既存の大規模コードベースの理解・調査（code comprehension）を支援することに特化している点が特徴的である。同社の調査によれば、エンジニアリング作業時間の約70%は新規コードの記述よりも既存システムの読解・理解に費やされているとされる。
Asimovの具体的な機能は以下の通りである。

GitHubリポジトリ、アーキテクチャドキュメント、Slack/Teamsのチャット履歴、課題管理システムなどを継続的にインデックス化し、コードベースと組織知識の包括的なナレッジグラフを構築する
「認証フローを説明して」などの質問に対し、具体的なソースファイル・コミット・チャットメッセージへの行レベルの引用を添えた詳細な回答を提供する
ユーザーからの修正・フィードバックを永続的なメモリに取り込み、回答の精度を継続的に向上させる
AWS・Azure・Google Cloud上の顧客のバーチャルプライベートクラウド環境内にセルフホスト型アプライアンスとして展開され、すべての推論処理が顧客のクラウドアカウント内で実行される
主なユースケースとして、新規エンジニアのオンボーディング、レガシーモジュールのデバッグ、アーキテクチャドキュメントの自動生成、技術的負債の発見などが挙げられる。


### フロンティアオープンモデルの開発

Reflection AIは、自律型コーディングエージェントに加えて、大規模なフロンティア言語モデルの開発も進めている。同社は「数十兆トークン」でトレーニングされたフロンティアモデルの公開を目指しており、Mixture-of-Experts（MoE）アーキテクチャを用いた大規模LLMおよび強化学習プラットフォームを構築したと発表している。
2026年3月時点ではフラッグシップのオープンウェイトモデルはまだ一般公開されておらず、Asimovもウェイトリスト制のまま。


## 資金調達

Reflection AIはステルス期間の2024年3月から2025年2月末にかけて内部で開発を進め、2025年3月に公式発表と同時に資金調達を公開した。

2025年3月（シード・シリーズA）
総額1億3000万ドルを調達。シードラウンド（2500万ドル）はSequoia CapitalとSV Angelが主導。シリーズA（1億500万ドル）はLightspeed Venture PartnersとCRVが共同主導し、Databricks Ventures、Conviction、Reid Hoffman、Alexandr Wang、Lachy Groomらが参加。調達後の評価額は約5億4500万ドルとされた。
2025年10月（シリーズB）
20億ドルを調達し、評価額は80億ドルに達した（約15倍の上昇）。NVIDIAが約8億ドルを拠出して本ラウンドを主導し、Lightspeed Venture Partners、Sequoia Capital、DST Global、1789 Capital、B Capital、GIC、Eric Schmidt（元Google CEO）、Eric Yuan（Zoom創業者）、Citi、CRVなどが参加した。
2026年（追加調達交渉）
2026年3月時点で、JPMorganやDisruptive AIなどが参加する形で少なくとも20億ドル規模・評価額250億ドル前後での追加調達交渉が進行中であると報じられた。


## 戦略的提携・位置付け



### NVIDIAおよびNemotronコアリション

NVIDIAはReflection AIの主要な戦略的パートナーであり、シリーズBにおける最大の出資者でもある。2026年3月16日のGTC（GPU Technology Conference）において、NVIDIAは「NVIDIA Nemotronコアリション」を発表し、Reflection AIはその創設メンバーとなった。
このコアリションには、Mistral AI、Perplexity、Black Forest Labs、LangChain、Cursor、Sarvam、Thinking Machines Labも参加しており、NVIDIA DGXクラウド上でオープンなフロンティアモデルを共同開発することを目的としている。コアリションの最初のプロジェクトはNVIDIAとMistral AIが共同開発するベースモデルであり、Nemotron 4ファミリーの基盤となる予定である。


### 競合環境

Reflection AIは自らを、OpenAIやAnthropicなど「クローズドフロンティアラボ」に対するオープンソース代替として、また中国のDeepSeekに対する「米国版」として位置付けている。競合企業としては、オープンモデル分野でMeta（Llama）・Mistral AI・DeepSeek・Alibaba（Qwen）、コーディングエージェント分野でAnthropicのClaude Code・CognitionのDevin・GitHub Copilotなどが挙げられる。
韓国の新世界グループ（Shinsegae Group）とのパートナーシップにより、250MWのソブリンAIファクトリー構築に向けた取り組みも進められている。


## 評価と批評

Reflection AIは短期間での急成長と著名な投資家からの支持を集めている一方、批評的な見方も存在する。2026年3月時点では、同社の中核的約束であるフロンティアオープンウェイトモデルがまだ公開されておらず、Asimovもウェイトリスト段階にとどまっていた。The Turing Postは「コーディング市場は既に競合が多く、Reflection AIはモデルの実際の提供よりも言説の先行が目立つ」と指摘した。
一方、Hugging FaceのCEOであるクレム・ドランゲ（Clem Delangue）は、シリーズBの発表に際し「米国のオープンソースAIにとって喜ばしいニュースだ」と評価した。


## 関連項目

AlphaGo
Google DeepMind
強化学習
大規模言語モデル
DeepSeek
Mistral AI
NVIDIA


## 脚注



## 外部リンク

Reflection AI 公式サイト
Sequoia Capital: Reflection AI — The Race to Unlock Superintelligence
TechCrunch: Reflection raises $2B（2025年10月）
