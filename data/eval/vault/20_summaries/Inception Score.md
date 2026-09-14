---
type: summary
status: draft
created: '2026-09-14'
updated: '2026-09-14'
sources:
- '[[10_sources/Inception Score]]'
tags: []
aliases:
- IS
---
# Inception Score

Inception Scoreは、生成モデルによって生成された画像の品質を評価するために使用されるアルゴリズムである。[[10_sources/Inception Score#p1]]
このスコアは、訓練されたInception v3画像分類モデルの出力に基づいて計算される。[[10_sources/Inception Score#p1]]
Inception Scoreは、生成画像が鮮明であり、かつ多様であるという2つの条件を満たすときに最大化される。[[10_sources/Inception Score#p2]]
Inception Scoreは生成画像の分布のみを評価するが、フレシェ開始距離は生成画像と実画像の分布を比較する。[[10_sources/Inception Score#p2]]
