from pathlib import Path

import pytest

from vault_lint.lint.citations import classify_citations
from vault_lint.lint.verify import VERIFY_SCHEMA, build_verify_prompt, judge_pair, verify_findings
from vault_lint.llm.embed_cache import EmbedCache
from vault_lint.llm.provider import FakeProvider
from vault_lint.vault.repo import Vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


class VecProvider(FakeProvider):
    """文字列ごとに固定ベクトルを返す。似た文は似たベクトルにする。"""
    TABLE = {
        "近い文。": [1.0, 0.0], "段落A": [0.98, 0.2], "遠い文。": [0.0, 1.0], "段落B": [0.0, 1.0],
    }

    def embed(self, texts):
        return [self.TABLE.get(t, [0.5, 0.5]) for t in texts]


def test_prompt_and_schema():
    p = build_verify_prompt("文。", ["p1 本文", "p2 本文"])
    assert "文。" in p and "p1 本文" in p and "p2 本文" in p
    assert VERIFY_SCHEMA["properties"]["verdict"]["enum"] == ["yes", "no", "partial"]


def test_embedding_supported_and_unsupported(tmp_path: Path):
    with EmbedCache(tmp_path / "c.sqlite", VecProvider()) as cache:
        kind, score, detail = judge_pair("近い文。", ["段落A"], "embedding", 0.75, cache, None)
        assert kind == "supported" and score is not None and score > 0.9 and "embedding" in detail
        kind, score, _ = judge_pair("近い文。", ["段落B"], "embedding", 0.75, cache, None)
        assert kind == "unsupported" and score < 0.75


def test_llm_verdicts(tmp_path: Path):
    p = FakeProvider(responses=[{"verdict": "yes", "reason": "r"}, {"verdict": "no", "reason": "違う"}, {"verdict": "partial", "reason": "半分"}])
    assert judge_pair("文。", ["段落"], "llm", 0.75, None, p)[0] == "supported"
    k, s, d = judge_pair("文。", ["段落"], "llm", 0.75, None, p)
    assert k == "unsupported" and s is None and "違う" in d
    assert judge_pair("文。", ["段落"], "llm", 0.75, None, p)[0] == "supported"


def test_llm_bad_response_raises(tmp_path: Path):
    p = FakeProvider(responses=[{"verdict": "maybe", "reason": ""}])
    with pytest.raises(ValueError, match="verdict"):
        judge_pair("文。", ["段落"], "llm", 0.75, None, p)


def test_both_skips_llm_when_similar(tmp_path: Path):
    p = FakeProvider(responses=[{"verdict": "no", "reason": "x"}])
    with EmbedCache(tmp_path / "c.sqlite", VecProvider()) as cache:
        kind, _, _ = judge_pair("近い文。", ["段落A"], "both", 0.75, cache, p)
        assert kind == "supported" and p.calls == []
        kind, _, detail = judge_pair("遠い文。", ["段落A"], "both", 0.75, cache, p)
        assert kind == "unsupported" and len(p.calls) == 1 and "llm" in detail and "embedding" in detail


def test_partial_is_supported_true_by_default_false_for_eval():
    p = FakeProvider(responses=[{"verdict": "partial", "reason": "半分"}])
    kind, _, _ = judge_pair("文。", ["段落"], "llm", 0.75, None, p)
    assert kind == "supported"
    p2 = FakeProvider(responses=[{"verdict": "partial", "reason": "半分"}])
    kind2, _, _ = judge_pair("文。", ["段落"], "llm", 0.75, None, p2, partial_is_supported=False)
    assert kind2 == "unsupported"


def test_verdict_cache_avoids_second_provider_call(tmp_path: Path):
    from vault_lint.llm.verdict_cache import VerdictCache

    p = FakeProvider(responses=[{"verdict": "yes", "reason": "r"}])
    with VerdictCache(tmp_path / "v.sqlite") as verdicts:
        k1, _, _ = judge_pair("文。", ["段落"], "llm", 0.75, None, p, verdicts=verdicts)
        assert k1 == "supported" and len(p.calls) == 1
        k2, _, _ = judge_pair("文。", ["段落"], "llm", 0.75, None, p, verdicts=verdicts)
        assert k2 == "supported" and len(p.calls) == 1  # 2回目はキャッシュにヒットしプロバイダを呼ばない


def test_verify_error_detail_redacts_api_key(tmp_path: Path):
    class BoomProvider(FakeProvider):
        def generate(self, prompt, schema):
            self.calls.append(prompt)
            raise RuntimeError("failed: https://x/?key=AIzaSyABCDEF1234567890 also AIzaSyZZZZZZZZZZZZZZZZZZZZ")

    v = Vault(FIXTURE)
    findings = classify_citations(v, v.read_note("20_summaries/機械学習の概要.md"))
    out, stats = verify_findings(v, findings, "llm", 0.75, None, BoomProvider())
    errored = [f for f in out if f.kind == "verify_error"]
    assert errored and stats.errors == len(errored)
    for f in errored:
        assert "AIza" not in f.detail and "key=" not in f.detail
        assert "[REDACTED]" in f.detail


def test_verify_findings_replaces_cited_only(tmp_path: Path):
    v = Vault(FIXTURE)
    note = v.read_note("20_summaries/機械学習の概要.md")
    findings = classify_citations(v, note)
    p = FakeProvider(responses=[{"verdict": "yes", "reason": ""}, {"verdict": "no", "reason": "違う"}])
    out, stats = verify_findings(v, findings, "llm", 0.75, None, p)
    kinds = [f.kind for f in out]
    assert kinds.count("cited") == 0
    assert kinds.count("supported") == 1 and kinds.count("unsupported") == 1
    assert kinds.count("uncited") == 2 and kinds.count("broken_citation") == 1
    assert stats.checked == 2 and stats.llm_calls == 2 and stats.errors == 0
    sup = [f for f in out if f.kind == "unsupported"][0]
    assert sup.citations and sup.detail.startswith("llm")


def test_verify_findings_none_is_noop_and_errors_are_recorded(tmp_path: Path):
    v = Vault(FIXTURE)
    findings = classify_citations(v, v.read_note("20_summaries/機械学習の概要.md"))
    out, stats = verify_findings(v, findings, "none", 0.75, None, None)
    assert out == findings and stats.checked == 0
    p = FakeProvider(responses=[])  # 応答が尽きて RuntimeError
    out, stats = verify_findings(v, findings, "llm", 0.75, None, p)
    assert stats.errors == 2 and [f.kind for f in out].count("verify_error") == 2
