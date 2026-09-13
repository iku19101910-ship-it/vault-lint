from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date as _date
from pathlib import Path

from vault_lint.eval.labels import LabelRow, read_labels, split_rows
from vault_lint.eval.metrics import Metrics, best_threshold, score
from vault_lint.lint.verify import DEFAULT_THRESHOLD, judge_pair
from vault_lint.llm.embed_cache import EmbedCache
from vault_lint.llm.provider import Provider
from vault_lint.llm.verdict_cache import VerdictCache
from vault_lint.vault.repo import Vault

_MIN_ERROR_ABORT_THRESHOLD = 2
_ERROR_ABORT_RATIO = 0.02


@dataclass(frozen=True)
class EvalMethodResult:
    method: str
    threshold: float
    metrics: Metrics
    llm_calls: int
    embed_misses: int
    errors: int
    partial_count: int
    recall_by_perturbation: dict[str, dict[str, float | int]]


@dataclass(frozen=True)
class EvalReport:
    date: str
    n_tune: int
    n_test: int
    results: tuple[EvalMethodResult, ...]
    seed: int
    provider: str
    model: str
    embed_model: str
    labels_path: str
    labels_sha256: str
    class_balance: dict[str, dict[str, int]]
    aborted: bool = False


def _paragraph(vault: Vault, row: LabelRow) -> str:
    return vault.source_paragraphs(row.source_rel)[row.paragraph - 1].text


def _tune_threshold(vault: Vault, rows: list[LabelRow], cache: EmbedCache) -> float:
    if not rows:
        return DEFAULT_THRESHOLD
    scores = [judge_pair(r.text, [_paragraph(vault, r)], "embedding", 0.0, cache, None)[1] or 0.0 for r in rows]
    t, _ = best_threshold(scores, [r.label for r in rows])
    return t


def _recall_by_perturbation(rows: list[LabelRow], pred: list[str]) -> dict[str, dict[str, float | int]]:
    out: dict[str, dict[str, float | int]] = {}
    kinds = sorted({r.perturbation for r in rows if r.perturbation})
    for k in kinds:
        idx = [i for i, r in enumerate(rows) if r.perturbation == k]
        hit = sum(1 for i in idx if pred[i] == "unsupported")
        out[k] = {"recall": hit / len(idx) if idx else 0.0, "n": len(idx)}
    return out


def _prewarm_embeddings(vault: Vault, rows: list[LabelRow], cache: EmbedCache) -> None:
    texts: set[str] = set()
    for r in rows:
        texts.add(r.text)
        texts.add(_paragraph(vault, r))
    if texts:
        cache.embed(sorted(texts))


def _evaluate(
    vault: Vault, rows: list[LabelRow], method: str, threshold: float,
    cache: EmbedCache | None, provider: Provider, verdicts: VerdictCache | None = None,
) -> EvalMethodResult:
    calls_before = len(provider.calls)
    misses_before = cache.misses if cache else 0
    pred: list[str] = []
    scored_rows: list[LabelRow] = []
    errors = 0
    partial = 0
    for r in rows:
        try:
            kind, _, detail = judge_pair(
                r.text, [_paragraph(vault, r)], method, threshold, cache, provider,
                partial_is_supported=False, verdicts=verdicts,
            )
        except (ValueError, RuntimeError, OSError):
            errors += 1
            continue
        if "llm: partial" in detail:
            partial += 1
        pred.append(kind)
        scored_rows.append(r)
    return EvalMethodResult(
        method=method, threshold=threshold, metrics=score(pred, [r.label for r in scored_rows]),
        llm_calls=len(provider.calls) - calls_before,
        embed_misses=(cache.misses - misses_before) if cache else 0,
        errors=errors, partial_count=partial,
        recall_by_perturbation=_recall_by_perturbation(scored_rows, pred),
    )


def render_eval_markdown(report: EvalReport) -> str:
    lines = [
        f"# Eval Report {report.date}", "",
        f"- tune: {report.n_tune} 件 / test: {report.n_test} 件",
        f"- seed: {report.seed} / provider: {report.provider} / model: {report.model} / embed_model: {report.embed_model}",
        f"- labels: {report.labels_path} (sha256={report.labels_sha256[:12]}…)",
        f"- class balance: tune supported={report.class_balance['tune']['supported']} unsupported={report.class_balance['tune']['unsupported']}"
        f" / test supported={report.class_balance['test']['supported']} unsupported={report.class_balance['test']['unsupported']}",
    ]
    if report.aborted:
        lines.append("- **中断（aborted）: エラー率が高いため途中で打ち切りました**")
    lines += [
        "",
        "| method | threshold | precision | recall | F1 | accuracy | LLM calls | errors | partial |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in report.results:
        m = r.metrics
        threshold_display = "—" if r.method == "llm" else f"{r.threshold:.2f}"
        lines.append(
            f"| {r.method} | {threshold_display} | {m.precision:.3f} | {m.recall:.3f} | {m.f1:.3f} | "
            f"{m.accuracy:.3f} | {r.llm_calls} | {r.errors} | {r.partial_count} |"
        )
    lines += ["", "## 摂動種別ごとの再現率", ""]
    for r in report.results:
        parts = ", ".join(f"{k}={v['recall']:.2f} (n={v['n']})" for k, v in r.recall_by_perturbation.items()) or "-"
        lines.append(f"- {r.method}: {parts}")
    return "\n".join(lines) + "\n"


def run_eval(
    vault_root: Path, labels_path: Path, provider: Provider, methods: tuple[str, ...], seed: int,
    embed_cache_path: Path, out_dir: Path, date: str | None = None,
    provider_name: str = "?", model: str = "?", embed_model: str = "?",
) -> EvalReport:
    vault = Vault(vault_root)
    rows = read_labels(labels_path)
    if not rows:
        raise ValueError(f"正解データが空です: {labels_path}")
    for method in methods:
        if method not in ("embedding", "llm", "both"):
            raise ValueError(f"未知の方式です: {method}")

    tune, test = split_rows(rows, seed)
    date = date or _date.today().isoformat()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[EvalMethodResult] = []
    needs_cache = any(m in ("embedding", "both") for m in methods)
    cache = EmbedCache(embed_cache_path, provider) if needs_cache else None
    verdicts = VerdictCache(out_dir / "verdict_cache.sqlite")
    abort_error: RuntimeError | None = None
    try:
        if cache:
            _prewarm_embeddings(vault, tune + test, cache)
        threshold = _tune_threshold(vault, tune, cache) if cache else DEFAULT_THRESHOLD
        for method in methods:
            r = _evaluate(
                vault, test, method, threshold, cache if method != "llm" else None, provider, verdicts=verdicts
            )
            results.append(r)
            limit = max(_MIN_ERROR_ABORT_THRESHOLD, _ERROR_ABORT_RATIO * len(test))
            if r.errors > limit:
                abort_error = RuntimeError(
                    f"照合エラーが多すぎます（{r.errors}/{len(test)}）。レート制限や鍵を確認してください"
                )
                break
    finally:
        if cache:
            cache.close()
        verdicts.close()

    class_balance = {
        split_name: {
            "supported": sum(1 for r in split_rows_ if r.label == "supported"),
            "unsupported": sum(1 for r in split_rows_ if r.label == "unsupported"),
        }
        for split_name, split_rows_ in (("tune", tune), ("test", test))
    }
    labels_sha256 = hashlib.sha256(Path(labels_path).read_bytes()).hexdigest()
    report = EvalReport(
        date=date, n_tune=len(tune), n_test=len(test), results=tuple(results),
        seed=seed, provider=provider_name, model=model, embed_model=embed_model,
        labels_path=str(labels_path), labels_sha256=labels_sha256, class_balance=class_balance,
        aborted=abort_error is not None,
    )
    (out_dir / f"eval_{date}.md").write_text(render_eval_markdown(report), encoding="utf-8")
    payload = asdict(report)
    for r in payload["results"]:
        m = r.pop("metrics")
        r["metrics"] = {
            **m, "precision": Metrics(**m).precision, "recall": Metrics(**m).recall,
            "f1": Metrics(**m).f1, "accuracy": Metrics(**m).accuracy,
        }
    (out_dir / f"eval_{date}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if abort_error is not None:
        raise abort_error
    return report
