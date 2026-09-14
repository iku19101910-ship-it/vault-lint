---
type: summary
status: draft
created: '2026-09-14'
updated: '2026-09-14'
sources:
- '[[10_sources/Bag-of-words]]'
- '[[10_sources/Feature hashing]]'
tags: []
aliases:
- BoWモデル
- BoW
---
# Bag-of-wordsモデルの要約

Bag-of-wordsモデルはテキストを順序を持たない単語の多重集合として表現するモデルである。[[10_sources/Bag-of-words#p1]]
語順を無視して各単語の出現頻度を特徴量として用いることで文書分類などに広く利用される。[[10_sources/Bag-of-words#p1]][[10_sources/Bag-of-words#p4]]
日本語のような言語では文中の単語を分割するために形態素解析が用いられる。[[10_sources/Bag-of-words#p2]]
辞書を保持せずに実装する手法としてFeature Hashingなどが存在する。[[10_sources/Bag-of-words#p6]]

## Feature hashing より（2026-09-14）

自由形式テキストからBag-of-words表現が作られる。[[10_sources/Feature hashing#p2]]
文書集合に対するBag of wordsはDocument-term matrixと見なされる。[[10_sources/Feature hashing#p2]]
