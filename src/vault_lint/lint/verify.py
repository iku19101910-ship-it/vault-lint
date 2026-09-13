from __future__ import annotations

import re
from dataclasses import dataclass, replace

from vault_lint.llm.embed_cache import EmbedCache, cosine
from vault_lint.llm.provider import Provider
from vault_lint.llm.verdict_cache import VerdictCache
from vault_lint.models import LintFinding
from vault_lint.vault.repo import Vault

METHODS = ("none", "embedding", "llm", "both")
DEFAULT_THRESHOLD = 0.75

VERIFY_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["yes", "no", "partial"],
                    "description": "yes: 段落だけで文の内容が裏付けられる / partial: 一部だけ / no: 裏付けられない、または矛盾する"},
        "reason": {"type": "string", "description": "判定理由を1文で"},
    },
    "required": ["verdict", "reason"],
}

_PROMPT = """次の「文」が、次の「段落」だけを根拠にして正しいと言えるかを判定してください。
一般知識や推測は使わず、段落に書かれていることだけで判断します。
- yes: 段落の内容だけで文が裏付けられる
- partial: 文の一部だけが裏付けられる
- no: 段落に書かれていない、または段落と矛盾する
JSON で verdict と reason を返してください。

## 文
{sentence}

## 段落
{paragraphs}
"""

# APIキーなどの秘匿情報がエラー文言経由で報告書に残らないように除去する。
_SECRET_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]+|key=[^&\s]+")


def _sanitize_error(text: str) -> str:
    return _SECRET_PATTERN.sub("[REDACTED]", text)


@dataclass
class VerifyStats:
    checked: int = 0
    llm_calls: int = 0
    embed_misses: int = 0
    errors: int = 0


def build_verify_prompt(sentence: str, paragraphs: list[str]) -> str:
    body = "\n\n".join(f"[{i + 1}] {p}" for i, p in enumerate(paragraphs))
    return _PROMPT.format(sentence=sentence, paragraphs=body)


def _embedding_score(sentence: str, paragraphs: list[str], cache: EmbedCache) -> tuple[float, int]:
    vectors = cache.embed([sentence, *paragraphs])
    scores = [cosine(vectors[0], v) for v in vectors[1:]]
    best = max(range(len(scores)), key=lambda i: scores[i])
    return scores[best], best + 1


def _llm_verdict(
    sentence: str, paragraphs: list[str], provider: Provider, verdicts: VerdictCache | None = None,
) -> tuple[str, str]:
    model_tag = getattr(provider, "_model", "default")
    if verdicts is not None:
        cached = verdicts.get(model_tag, sentence, paragraphs)
        if cached is not None:
            return cached["verdict"], cached["reason"]
    data = provider.generate(build_verify_prompt(sentence, paragraphs), VERIFY_SCHEMA)
    verdict = data.get("verdict") if isinstance(data, dict) else None
    if verdict not in ("yes", "no", "partial"):
        raise ValueError(f"LLM の verdict が不正です: {verdict!r}")
    reason = str(data.get("reason", "")).strip()
    if verdicts is not None:
        verdicts.put(model_tag, sentence, paragraphs, verdict, reason)
    return verdict, reason


def judge_pair(
    sentence: str, paragraphs: list[str], method: str, threshold: float,
    cache: EmbedCache | None, provider: Provider | None,
    partial_is_supported: bool = True, verdicts: VerdictCache | None = None,
) -> tuple[str, float | None, str]:
    if method not in ("embedding", "llm", "both"):
        raise ValueError(f"未知の照合方式です: {method}")
    if method in ("embedding", "both"):
        if cache is None:
            raise ValueError("embedding 方式には EmbedCache が必要です")
        score, idx = _embedding_score(sentence, paragraphs, cache)
        emb_detail = f"embedding max={score:.2f} (段落{idx}, 閾値{threshold:.2f})"
        if method == "embedding" or score >= threshold:
            kind = "supported" if score >= threshold else "unsupported"
            return kind, score, emb_detail
    else:
        score, emb_detail = None, ""
    if provider is None:
        raise ValueError("llm 方式には Provider が必要です")
    verdict, reason = _llm_verdict(sentence, paragraphs, provider, verdicts)
    if verdict == "no":
        kind = "unsupported"
    elif verdict == "partial":
        kind = "supported" if partial_is_supported else "unsupported"
    else:
        kind = "supported"
    llm_detail = f"llm: {verdict} — {reason}" if reason else f"llm: {verdict}"
    detail = f"{llm_detail}; {emb_detail}" if emb_detail else llm_detail
    return kind, score, detail


def _paragraph_texts(vault: Vault, finding: LintFinding) -> list[str]:
    texts = []
    for c in finding.citations:
        paragraphs = vault.source_paragraphs(c.source_rel)
        texts.append(paragraphs[c.paragraph - 1].text)
    return texts


def verify_findings(
    vault: Vault, findings: list[LintFinding], method: str, threshold: float,
    cache: EmbedCache | None, provider: Provider | None, verdicts: VerdictCache | None = None,
) -> tuple[list[LintFinding], VerifyStats]:
    stats = VerifyStats()
    if method == "none":
        return list(findings), stats
    out: list[LintFinding] = []
    misses_before = cache.misses if cache else 0
    calls_before = len(provider.calls) if provider else 0
    for f in findings:
        if f.kind != "cited":
            out.append(f)
            continue
        stats.checked += 1
        try:
            kind, score, detail = judge_pair(
                f.text, _paragraph_texts(vault, f), method, threshold, cache, provider, verdicts=verdicts
            )
            out.append(replace(f, kind=kind, score=score, detail=detail))
        except (ValueError, RuntimeError, OSError) as e:
            stats.errors += 1
            out.append(replace(f, kind="verify_error", detail=f"照合できませんでした: {_sanitize_error(str(e))}"))
    stats.embed_misses = (cache.misses - misses_before) if cache else 0
    stats.llm_calls = (len(provider.calls) - calls_before) if provider else 0
    return out, stats
