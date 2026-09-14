---
type: source
status: reviewed
created: 2026-09-14
updated: 2026-09-14
sources: []
tags: [wikipedia, 機械学習]
source_url: https://ja.wikipedia.org/wiki/Anthropic%E7%B5%8C%E6%B8%88%E6%8C%87%E6%A8%99
license: CC BY-SA 4.0
retrieved: 2026-09-14
---
# Anthropic経済指標

Anthropic経済指標（アンスロピックけいざいしひょう、英: Anthropic Economic Index、略称：AEI）は、人工知能が労働市場および経済全体に与える影響を継続的に追跡・分析するために、Anthropicが2025年2月に立ち上げた研究イニシアティブである。
Claudeとの匿名化された実際の会話データを大規模に分析することで、AIが経済のいかなる職種・タスクにどのように活用されているかを実証的に明らかにしている。データセットはオープンソース化され、外部研究者による利用が可能となっている。


## 概要

Anthropic経済指標は、AI技術が労働市場に与える影響についての体系的な実証データが不足しているという問題意識から生まれた。
AIの雇用への影響をめぐっては多くの推測や予測が存在するが、実際の利用データに基づく分析は乏しかった。
AnthropicはClaude.aiおよびAnthropicの一次APIを通じた実際の会話を匿名化・集計し、米国労働省の職業情報ネットワーク（O*NET）の職業分類体系と照合することで、どの職種・タスクにAIが活用されているかを定量的に把握する手法を確立した。
分析には「Clio」と呼ばれるAnthropicのプライバシー保護型分析システムを活用する。これにより、個々のユーザーのプライバシーを守りながら、数百万件規模の会話データから集計的な洞察を引き出すことが可能となっている。収集されたデータセットは外部研究者や政策立案者に向けてオープンソースで公開されており、Hugging Face上で入手できる。


## 背景・開発経緯

AIの経済的影響に関する学術研究の多くは、アンケート調査や間接的な代理指標に依存してきた。Anthropicの研究チームは、これに代わる直接的・実証的な手法として、実際のAI利用データを経済分析に活用する枠組みを構築した。
2025年2月10日に初回レポートとともに公式に発表された。初回レポートの主要著者は、クナル・ハンダ（Kunal Handa）、アレックス・タムキン（Alex Tamkin）、マイルズ・マケイン（Miles McCain）、サフラン・フアン（Saffron Huang）、エシン・ドゥルムス（Esin Durmus）、スチュアート・J・リッチー（Stuart Ritchie）、ダリオ・アモデイ（Dario Amodei）、ジャリッド・カプラン（Jared Kaplan）、ジャック・クラーク（Jack Clark）、ディープ・ガングリ（Deep Ganguli）らAnthropicの研究者である。
Anthropicはレポートの定期的な更新を通じて、AIの経済的影響をリアルタイムに近い形で追跡することを目的とし、政策立案者・経済学者・雇用研究者が十分な準備期間をもって対応できるよう設計されている。


## 主な内容・特徴



### 分析手法

Anthropic経済指標の分析の中核は、実際のClaude利用会話を米国労働省O*NETデータベースの約2万件の職業関連タスク定義に自動的に対応付けるという手法にある。Clioシステムがタスクの階層ツリーを生成し、各会話を最も適切なO*NETタスクに分類する。これにより、実際のAI利用を職種・スキル・賃金水準などの経済的属性と結びつけることが可能になる。


### 協働モード分類

本指標は、AIとの協働パターンを「拡張（Augmentation）」と「自動化（Automation）」の二つのモードに分類して分析する。

拡張（Augmentation）
ユーザーとAIが協力してタスクを遂行するモード。学習・検証・反復的なブレインストーミングなど、人間の能力をAIが補完・強化する形態。初回レポートでは57%がこのモードであった。
自動化（Automation）
AIがタスクを直接かつ独立して完了するモード。文書整形や定型的なコード生成など、人間の直接的な関与が最小限のもの。初回レポートでは43%がこのモードであった。


### 経済プリミティブ

2026年1月公開の第4回レポートから、「経済プリミティブ（Economic Primitives）」と呼ばれる5つの基礎的指標が導入された。これらはClaudeに匿名化された会話内容について一連の質問に回答させることで導出される。

タスク複雑度（Task Complexity）
タスクを理解・完了するのに必要な教育年数や所要時間として定量化されるタスクの難易度。
スキルレベル（Skill Level）
AIおよびユーザー双方のスキル水準を推定する指標。
利用目的（Purpose）
業務・教育・個人利用の三区分。
AI自律度（AI Autonomy）
ユーザーがClaudeに与えている自律性の程度。指示型（Directive）・タスク反復型・学習型などのサブカテゴリに分類される。
成功率（Success）
Claudeがタスクをどれほど成功裡に完了したかの推定値。


### Anthropic AI利用指数（AUI）

第3回レポート（2025年9月）から導入された指数。特定の地域が生産年齢人口規模に対してClaude利用が過剰であるか過小であるかを示す。AUIが1を上回る場合は人口規模以上に集中利用が行われており、1を下回る場合は相対的に利用が少ないことを意味する。


## 報告書の一覧

Anthropic経済指標は継続的なシリーズとして発表されており、2026年3月時点で5回のレポートが公開されている。


### 第1回レポート（2025年2月）

2025年12月から2026年1月のClaude.ai会話データ（約400万件）を分析した初回レポート。コンピュータ・数学系タスクが全利用の37.2%を占め、職種全体の36%が関連タスクの4分の1以上にAIを利用していると報告した。拡張モード57%・自動化モード43%という分布を確認した。データセットをオープンソース化してHugging Face上で公開した。


### 第2回レポート（2025年3月）

Claude 3.7 Sonnetのデータを用いた追加分析と、タスククラスター別の詳細な洞察を提供した。


### 第3回レポート（2025年9月）

2025年8月のClaude.aiおよびAPIの各100万件の会話データを分析した。150か国以上の地域別利用パターン、米国の州別データ、企業がAPIを通じてClaudeを展開するパターンを初めて体系的に調査した。指示型タスク委任が過去8か月間で27%から39%に上昇し、ユーザーがClaudeにより多くの自律性を与えるようになったことを確認した。また、AI利用が高所得国に偏在していることも明らかにした。


### 第4回レポート（2026年1月）

2025年11月の約200万件の会話データを分析した。著者はルース・アペル（Ruth Appel）、マクシム・マッセンコフ（Maxim Massenkoff）、ピーター・マクロリー（Peter McCrory）らである。経済プリミティブ5指標を導入し、大学卒業レベルのタスク（教育年数16年相当）で平均12倍の作業高速化が確認された。また、AI利用が関連タスクの25%以上に及ぶ職種の割合が、2025年1月時点の36%から49%に上昇したことも報告された。


### 第5回レポート（2026年3月）

2026年2月のデータを分析した「学習曲線（Learning Curves）」レポート。著者はマクシム・マッセンコフ（Maxim Massenkoff）、エヴァ・リュービッチ（Eva Lyubich）、ピーター・マクロリー（Peter McCrory）、ルース・アペル（Ruth Appel）、ライアン・ヘラー（Ryan Heller）らである。利用経験の長いユーザーほど高価値タスクに取り組み、成功率も高いという「学習曲線」の存在を実証した。利用用途の分散化（上位10タスクのシェアが24%から19%に低下）や、低賃金タスクへのAI採用拡大も確認された。


## 主な知見

Anthropic経済指標レポートで得られた主な知見は以下の通りである。
AI利用はコンピュータ・数学関連のタスクに集中しており、Claude.aiの全会話の約3分の1、APIトラフィックでは約半数を占める。ただし、知識集約型分野での利用は増加傾向にある。
AI利用の地理的偏在は持続的であり、各国のGDP一人当たりと強い相関関係がある。一方、米国内の州間格差については収束の傾向が見られ、コンピュータ・数学系専門職の集積が高い州ほどAI利用率が高い。
複雑なタスクほどAIによる生産性向上効果が大きく、大学卒業レベルの知識を要するタスクでは平均12倍の作業高速化が確認された。ただし、タスクの複雑度が増すと成功率は低下する傾向にある。
AI利用の主要なパターンは拡張（Augmentation）であり、利用者がClaudeと協働してタスクを完成させるインタラクションが主流を占めている。
利用者の経験年数と成果には相関があり、経験豊富なユーザーはより高価値のタスクを遂行し、成功率も高い。


## 影響・評価

Anthropic経済指標は、AIの経済的影響を実際の利用データから実証的に分析した先駆的研究として、経済学・労働政策・AI研究の分野において注目されている。エリック・ブリニョルフソン（Erik Brynjolfsson）らによる外部研究者がこのデータを活用した労働市場変化の分析を発表するなど、経済学コミュニティでの活用も始まっている。
一方で、Claudeの会話データをClaudeが分類するという循環的手法、Claude利用者が経済全体を代表しない可能性、実際の職場でのアウトカムが反映されないといった方法論上の限界も研究チーム自身によって指摘されている。


## 論文・レポート

"Which Economic Tasks are Performed with AI? Evidence from Millions of Claude Conversations" — Kunal Handa, Alex Tamkin, Miles McCain, Saffron Huang, Esin Durmus, Sarah Heck, Jared Mueller, Jerry Hong, Stuart Ritchie, Tim Belonax, Kevin K. Troy, Dario Amodei, Jared Kaplan, Jack Clark, Deep Ganguli（2025年2月11日）
"Anthropic Economic Index Report: Uneven Geographic and Enterprise AI Adoption" — Ruth Appel, Peter McCrory, Alex Tamkin, Miles McCain, Tyler Neylon, Michael Stern（2025年11月19日）
"Anthropic Economic Index Report: Economic Primitives" — Ruth Appel, Maxim Massenkoff, Peter McCrory, Miles McCain, Ryan Heller, Tyler Neylon, Alex Tamkin（2026年1月15日）
"Anthropic Economic Index Report: Learning Curves" — Maxim Massenkoff, Eva Lyubich, Peter McCrory, Ruth Appel, Ryan Heller（2026年3月24日）


## 関連項目

Anthropic
Claude
生成AI
O*NET
労働経済学


## 脚注



## 外部リンク

Anthropic Economic Index 公式ページ（Anthropic）
Anthropic経済指標の発表ブログ記事（Anthropic、2025年2月10日）
Anthropic Economic Index データセット（Hugging Face）
第1回レポート論文（arXiv:2503.04761）
第3回レポート論文（arXiv:2511.15080）
