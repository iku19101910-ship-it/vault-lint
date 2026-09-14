---
type: concept
status: draft
created: '2026-09-14'
updated: '2026-09-14'
sources:
- '[[10_sources/Isolation forest]]'
tags: []
aliases:
- iTree
- 孤立木
---
# Isolation Tree

数学的には、この再帰的な分割処理は、Isolation Treeと呼ばれる木構造として表現できる。[[10_sources/Isolation forest#p7]]
iTreeを構築する際、アルゴリズムは特徴量と分割値をランダムに選択し、部分集合を再帰的に分割する。[[10_sources/Isolation forest#p60]]
iTreeの構築が完了すると、集合に含まれる各データ点は、いずれかの外部ノードにおいて孤立する。[[10_sources/Isolation forest#p70]]
