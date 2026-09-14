---
type: concept
status: draft
created: '2026-09-14'
updated: '2026-09-14'
sources:
- '[[10_sources/Isolation forest]]'
tags: []
aliases:
- iForest
---
# Isolation Forest

Isolation Forestは、正常なデータのモデルを構築するのではなく、データセット内の異常な点を直接孤立させるという異なるアプローチを採用している。[[10_sources/Isolation forest#p2]]
iForestはこの原理に基づき、データセットに対して複数のIsolation Treeを構築する。[[10_sources/Isolation forest#p4]]
iForestアルゴリズムは、データセット内の異常データは、正常データと比べてほかのデータから分離、すなわち孤立させやすいという性質に基づいている。[[10_sources/Isolation forest#p6]]
