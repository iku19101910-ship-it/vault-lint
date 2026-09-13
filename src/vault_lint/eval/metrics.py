from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Metrics:
    tp: int
    fp: int
    fn: int
    tn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    @property
    def accuracy(self) -> float:
        total = self.tp + self.fp + self.fn + self.tn
        return (self.tp + self.tn) / total if total else 0.0


def score(pred: list[str], gold: list[str], positive: str = "unsupported") -> Metrics:
    if len(pred) != len(gold):
        raise ValueError("pred と gold の長さが違います")
    tp = fp = fn = tn = 0
    for p, g in zip(pred, gold):
        if p == positive and g == positive:
            tp += 1
        elif p == positive:
            fp += 1
        elif g == positive:
            fn += 1
        else:
            tn += 1
    return Metrics(tp, fp, fn, tn)


def best_threshold(scores: list[float], gold: list[str], candidates: list[float] | None = None) -> tuple[float, Metrics]:
    if candidates is None:
        candidates = [round(0.50 + 0.05 * i, 2) for i in range(10)]
    if not candidates:
        raise ValueError("candidates が空です")
    ordered = sorted(candidates)

    def _metrics_at(t: float) -> Metrics:
        pred = ["unsupported" if s < t else "supported" for s in scores]
        return score(pred, gold)

    best_t = ordered[0]
    best_m = _metrics_at(best_t)
    for t in ordered[1:]:
        m = _metrics_at(t)
        if m.f1 > best_m.f1:
            best_t, best_m = t, m
    return best_t, best_m
