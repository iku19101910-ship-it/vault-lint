from vault_lint.eval.metrics import Metrics, best_threshold, score


def test_score_counts_and_rates():
    m = score(["unsupported", "supported", "unsupported", "supported"],
              ["unsupported", "unsupported", "supported", "supported"])
    assert (m.tp, m.fp, m.fn, m.tn) == (1, 1, 1, 1)
    assert m.precision == 0.5 and m.recall == 0.5 and m.f1 == 0.5 and m.accuracy == 0.5


def test_zero_division_is_zero():
    m = Metrics(0, 0, 0, 3)
    assert m.precision == 0.0 and m.recall == 0.0 and m.f1 == 0.0


def test_best_threshold_prefers_max_f1_then_smallest():
    scores = [0.9, 0.8, 0.6, 0.4]
    gold = ["supported", "supported", "unsupported", "unsupported"]
    t, m = best_threshold(scores, gold, candidates=[0.5, 0.7, 0.85])
    assert t == 0.7 and m.f1 == 1.0
