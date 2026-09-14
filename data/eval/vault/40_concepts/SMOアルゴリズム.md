---
type: concept
status: draft
created: '2026-09-14'
updated: '2026-09-14'
sources:
- '[[10_sources/LIBSVM]]'
- '[[10_sources/逐次最小問題最適化法]]'
tags: []
aliases:
- Sequential Minimal Optimization
- 逐次最小問題最適化法
---
# SMOアルゴリズム

LIBSVMはカーネル法を用いたサポートベクターマシンの学習に使うSMOアルゴリズムを実装している。[[10_sources/LIBSVM#p1]]

## 逐次最小問題最適化法 より（2026-09-14）

SMOは最適化問題を解くための反復型アルゴリズムである[[10_sources/逐次最小問題最適化法#p8]]
すべてのラグランジュ乗数がKKT条件を十分に満たすとき全体の最適化が終了する[[10_sources/逐次最小問題最適化法#p41]]
