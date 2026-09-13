from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from vault_lint.compile.apply import approve, reject
from vault_lint.compile.proposals import list_proposals
from vault_lint.ui.data import (
    filter_findings, latest, load_eval_reports, load_lint_reports, paragraph_text, proposal_diff, trend_table,
)
from vault_lint.vault.repo import Vault

FAIL_KINDS = ("uncited", "unsupported", "broken_citation", "broken_link", "ambiguous_link", "verify_error", "parse_error")
TREND_KINDS = ("uncited", "unsupported", "broken_citation", "verify_error")
_DEFAULT_REPORTS = "reports"
_DEFAULT_PROPOSALS = "proposals"

st.set_page_config(page_title="vault-lint", layout="wide")
st.title("vault-lint")

with st.sidebar:
    st.header("設定")
    vault_dir_str = st.text_input("vault", os.environ.get("VAULT_LINT_VAULT", ""))
    reports_dir_str = st.text_input("reports", os.environ.get("VAULT_LINT_REPORTS", ""))
    if not reports_dir_str.strip():
        reports_dir_str = _DEFAULT_REPORTS
        st.caption(f"reports が未入力のため既定値を使用します: {_DEFAULT_REPORTS}")
    proposals_dir_str = st.text_input("proposals", os.environ.get("VAULT_LINT_PROPOSALS", ""))
    if not proposals_dir_str.strip():
        proposals_dir_str = _DEFAULT_PROPOSALS
        st.caption(f"proposals が未入力のため既定値を使用します: {_DEFAULT_PROPOSALS}")
    reports_dir = Path(reports_dir_str)
    proposals_dir = Path(proposals_dir_str)
    state_path = Path(st.text_input("state", os.environ.get("VAULT_LINT_STATE", "reports/state.json")))
    decisions_path = Path(st.text_input("decisions", os.environ.get("VAULT_LINT_DECISIONS", "reports/decisions.jsonl")))

lint_res = load_lint_reports(reports_dir)
for err in lint_res.errors:
    st.warning(f"読み込めない報告: {err}")
vault_dir = Path(vault_dir_str) if vault_dir_str.strip() else None
vault = Vault(vault_dir) if vault_dir is not None and vault_dir.is_dir() else None
if vault is None:
    st.warning("vault のパスが正しくありません")

tab_trend, tab_findings, tab_proposals, tab_eval = st.tabs(["推移", "警告", "提案", "評価"])

with tab_trend:
    rows = trend_table(lint_res.reports, TREND_KINDS)
    if rows:
        st.line_chart(pd.DataFrame(rows).set_index("date"))
    else:
        st.info("lint の報告がまだありません")

with tab_findings:
    rep = latest(lint_res.reports)
    if rep is None:
        st.info("lint の報告がまだありません")
    else:
        st.markdown(f"最新の報告: **{rep['date']}**")
        if "verify" in rep:
            v = rep["verify"]
            st.caption(f"照合: method={v.get('method')} checked={v.get('checked')} llm_calls={v.get('llm_calls')} errors={v.get('errors')}")
        all_kinds = sorted(rep.get("counts", {}).keys())
        kinds = st.multiselect("種別", all_kinds, default=[k for k in all_kinds if k in FAIL_KINDS])
        note_q = st.text_input("ノート名で絞る", "")
        findings = filter_findings(rep, set(kinds), note_q)
        if not findings:
            st.info("該当する警告はありません（種別の選択を確認してください）")
        for f in findings:
            where = f"{f['note_rel']}:{f['line_no']}" if f.get("line_no") else f["note_rel"]
            with st.expander(f"[{f['kind']}] {where} — {f['text']}"):
                left, right = st.columns(2)
                with left:
                    if f.get("detail"):
                        st.write(f["detail"])
                    if f.get("score") is not None:
                        st.write(f"score: {f['score']:.2f}")
                with right:
                    for c in f.get("citations", []):
                        st.markdown(f"出典 `{c['source_rel']}#p{c['paragraph']}`")
                        if vault is not None:
                            st.code(paragraph_text(vault, c["source_rel"], int(c["paragraph"])), language="markdown")

with tab_proposals:
    pending = list_proposals(proposals_dir)
    if not pending:
        st.info("保留中の提案はありません")
    diff_vault_root = vault_dir if vault_dir is not None else Path("__vault_lint_no_vault__")
    for p in pending:
        with st.expander(f"{p.id} — {p.source_rel}（{len(p.pages)} ページ）"):
            for page in proposal_diff(diff_vault_root, proposals_dir, p):
                st.markdown(f"**{page['target_rel']}** {'（追記）' if page['is_append'] else '（新規）'}")
                if page["is_append"]:
                    st.code(page["diff"], language="diff")
                else:
                    st.code(page["content"], language="markdown")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("承認", key=f"approve-{p.id}"):
                    try:
                        written = approve(vault_dir, proposals_dir, p.id, state_path, decisions_path)
                        st.success("書き込み: " + ", ".join(written))
                        st.rerun()
                    except Exception as e:  # 画面には理由を見せる
                        st.error(f"承認できませんでした: {e}")
            with col2:
                reason = st.text_input("却下理由", key=f"reason-{p.id}")
                if st.button("却下", key=f"reject-{p.id}"):
                    try:
                        reject(proposals_dir, p.id, decisions_path, reason or "理由なし")
                        st.success("却下しました")
                        st.rerun()
                    except Exception as e:
                        st.error(f"却下できませんでした: {e}")

with tab_eval:
    ev = load_eval_reports(reports_dir)
    for err in ev.errors:
        st.warning(f"読み込めない評価: {err}")
    rep = latest(ev.reports)
    if rep is None:
        st.info("評価の報告がまだありません")
    else:
        st.markdown(f"最新の評価: **{rep['date']}**（tune {rep.get('n_tune')} / test {rep.get('n_test')}）")
        table = [
            {"method": r["method"], "threshold": r["threshold"], **{k: r["metrics"].get(k) for k in ("precision", "recall", "f1", "accuracy")},
             "llm_calls": r.get("llm_calls"), "errors": r.get("errors")}
            for r in rep.get("results", [])
        ]
        st.dataframe(pd.DataFrame(table))
