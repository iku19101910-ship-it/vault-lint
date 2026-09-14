---
type: summary
status: draft
created: '2026-09-14'
updated: '2026-09-14'
sources:
- '[[10_sources/Feature hashing]]'
tags: []
aliases:
- フィーチャーハッシング
- Hashing Trick
---
# Feature Hashing

Feature Hashingは高速かつ省メモリな特徴量をベクトルに変換する手法である。[[10_sources/Feature hashing#p1]]
カーネルトリックに似せてHashing Trickとも呼ばれる。[[10_sources/Feature hashing#p1]]
ハッシュ関数を特徴量に適用し、その値をインデックスとして直接使用する。[[10_sources/Feature hashing#p1]]
文書分類における辞書保存のスペース問題や未知語の問題を回避するために利用される。[[10_sources/Feature hashing#p45]]
