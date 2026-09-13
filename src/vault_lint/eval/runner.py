from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date as _date
from pathlib import Path

from vault_lint.eval.labels import LabelRow, read_labels, split_rows
from vault_lint.eval.metrics import Metrics, best_threshold, score
from vault_lint.lint.verify import DEFAULT_THRESHOLD, judge_pair
from vault_lint.llm.embed_cache import EmbedCache
from vault_lint.llm.provider import Provider
from vault_lint.vault.repo import Vault


@dataclass(frozen=True)
class EvalMethodResult:
    method: str
    threshold: float
    metrics: Metrics
    llm_calls: int
    embed_misses: int
    errors: int
    recall_by_perturbation: dict[str, float]


@dataclass(frozen=True)
class EvalReport:
    date: str
    n_tune: int
    n_test: int
    results: tuple[EvalMethodResult, ...]


def _paragraph(vault: Vault, row: LabelRow) -> str:
    return vault.source_paragraphs(row.source_rel)[row.paragraph - 1].text


def _tune_threshold(vault: Vault, rows: list[LabelRow], cache: EmbedCache) -> float:
    if not rows:
        return DEFAULT_THRESHOLD
    scores = [judge_pair(r.text, [_paragraph(vault, r)], "embedding", 0.0, cache, None)[1] or 0.0 for r in rows]
    t, _ = best_threshold(scores, [r.label for r in rows])
    return t


def _recall_by_perturbation(rows: list[LabelRow], pred: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    kinds = sorted({r.perturbation for r in rows if r.perturbation})
    for k in kinds:
        idx = [i for i, r in enumerate(rows) if r.perturbation == k]
        hit = sum(1 for i in idx if pred[i] == "unsupported")
        out[k] = hit / len(idx) if idx else 0.0
    return out


def _evaluate(vault: Vault, rows: list[LabelRow], method: str, threshold: float,
              cache: EmbedCache | None, provider: Provider) -> EvalMethodResult:
    calls_before = len(provider.calls)
    misses_before = cache.misses if cache else 0
    pred: list[str] = []
    errors = 0
    for r in rows:
        try:
            kind, _, _ = judge_pair(r.text, [_paragraph(vault, r)], method, threshold, cache, provider)
        except (ValueError, RuntimeError, OSError):
            errors += 1
            kind = "supported"
        pred.append(kind)
    return EvalMethodResult(
        method=method, threshold=threshold, metrics=score(pred, [r.label for r in rows]),
        llm_calls=len(provider.calls) - calls_before,
        embed_misses=(cache.misses - misses_before) if cache else 0,
        errors=errors, recall_by_perturbation=_recall_by_perturbation(rows, pred),
    )


def render_eval_markdown(report: EvalReport) -> str:
    lines = [f"# Eval Report {report.date}", "", f"- tune: {report.n_tune} 件 / test: {report.n_test} 件", "",
             "| method | threshold | precision | recall | F1 | accuracy | LLM calls | errors |",
             "|---|---|---|---|---|---|---|---|"]
    for r in report.results:
        m = r.metrics
        lines.append(f"| {r.method} | {r.threshold:.2f} | {m.precision:.3f} | {m.recall:.3f} | {m.f1:.3f} | {m.accuracy:.3f} | {r.llm_calls} | {r.errors} |")
    lines += ["", "## 摂動種別ごとの再現率", ""]
    for r in report.results:
        parts = ", ".join(f"{k}={v:.2f}" for k, v in r.recall_by_perturbation.items()) or "-"
        lines.append(f"- {r.method}: {parts}")
    return "\n".join(lines) + "\n"


def run_eval(
    vault_root: Path, labels_path: Path, provider: Provider, methods: tuple[str, ...], seed: int,
    embed_cache_path: Path, out_dir: Path, date: str | None = None,
) -> EvalReport:
    vault = Vault(vault_root)
    rows = read_labels(labels_path)
    if not rows:
        raise ValueError(f"正解データが空です: {labels_path}")
    tune, test = split_rows(rows, seed)
    date = date or _date.today().isoformat()
    results: list[EvalMethodResult] = []
    needs_cache = any(m in ("embedding", "both") for m in methods)
    cache = EmbedCache(embed_cache_path, provider) if needs_cache else None
    try:
        threshold = _tune_threshold(vault, tune, cache) if cache else DEFAULT_THRESHOLD
        for method in methods:
            if method not in ("embedding", "llm", "both"):
                raise ValueError(f"未知の方式です: {method}")
            results.append(_evaluate(vault, test, method, threshold, cache if method != "llm" else None, provider))
    finally:
        if cache:
            cache.close()
    report = EvalReport(date=date, n_tune=len(tune), n_test=len(test), results=tuple(results))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"eval_{date}.md").write_text(render_eval_markdown(report), encoding="utf-8")
    payload = asdict(report)
    for r in payload["results"]:
        m = r.pop("metrics")
        r["metrics"] = {**m, "precision": Metrics(**m).precision, "recall": Metrics(**m).recall, "f1": Metrics(**m).f1, "accuracy": Metrics(**m).accuracy}
    (out_dir / f"eval_{date}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
