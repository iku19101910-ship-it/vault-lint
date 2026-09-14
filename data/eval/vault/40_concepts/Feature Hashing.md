---
type: concept
status: draft
created: '2026-09-14'
updated: '2026-09-14'
sources:
- '[[10_sources/Bag-of-words]]'
- '[[10_sources/Feature hashing]]'
tags: []
aliases:
- ハッシュトリック
- フィーチャーハッシング
---
# Feature Hashing

Feature Hashingは単語をハッシュ関数によって直接インデックスにマッピングする方法である。[[10_sources/Bag-of-words#p6]]
ハッシュ衝突が起こる可能性にはバケット数を増やすなどの方法で対応する。[[10_sources/Bag-of-words#p6]]

## Feature hashing より（2026-09-14）

Feature Hashingは任意の特徴をベクトルあるいは行列のインデックスに変換する手法である。[[10_sources/Feature hashing#p1]]
連想配列を走査するのではなくハッシュ関数を特徴量に適用する。[[10_sources/Feature hashing#p1]]
