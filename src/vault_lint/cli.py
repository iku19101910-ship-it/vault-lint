from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
from datetime import date as _date
from pathlib import Path

from vault_lint.compile.apply import approve as _approve
from vault_lint.compile.apply import reject as _reject
from vault_lint.compile.proposals import list_proposals
from vault_lint.compile.runner import run_compile
from vault_lint.eval.labels import extract_candidates, perturb, read_labels, write_labels
from vault_lint.eval.runner import render_eval_markdown, run_eval
from vault_lint.eval.wikipedia import fetch_category, urlopen_json
from vault_lint.lint.runner import run_lint
from vault_lint.lint.verify import DEFAULT_THRESHOLD
from vault_lint.llm.provider import ConfigError, get_provider
from vault_lint.vault.repo import Vault

_ALL_KINDS = ("uncited", "unsupported", "broken_citation", "broken_link", "ambiguous_link", "verify_error",
              "orphan", "duplicate", "parse_error", "supported", "cited")
_FAIL_KINDS = ("uncited", "unsupported", "broken_citation", "broken_link", "ambiguous_link", "verify_error", "parse_error")
_DEFAULT_PROPOSALS = Path("proposals")
_DEFAULT_STATE = Path("reports/state.json")
_DEFAULT_DECISIONS = Path("reports/decisions.jsonl")


def _date_type(value: str) -> str:
    _date.fromisoformat(value)
    return value


def _load_env(env_file: Path | None) -> None:
    from dotenv import load_dotenv
    path = env_file if env_file is not None else Path(".env")
    if env_file is not None and not path.is_file():
        raise FileNotFoundError(f".env ファイルが見つかりません: {path}")
    if path.is_file():
        load_dotenv(path, override=False)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vault-lint", description="Obsidian Vault の点検と編纂")
    sub = p.add_subparsers(dest="command", required=True)

    lint = sub.add_parser("lint", help="出典・構造の点検を実行する")
    lint.add_argument("--vault", required=True, type=Path, help="vault のルート")
    lint.add_argument("--reports", type=Path, default=Path("reports"), help="JSON 報告の出力先")
    lint.add_argument("--date", default=None, type=_date_type, help="報告日 YYYY-MM-DD（既定は今日）")
    lint.add_argument("--verify", default="none", choices=("none", "embedding", "llm", "both"))
    lint.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    lint.add_argument("--provider", default="gemini", choices=("gemini", "fake"))
    lint.add_argument("--env-file", type=Path, default=None)

    comp = sub.add_parser("compile", help="新規・変更資料から提案ページを生成する")
    comp.add_argument("--vault", required=True, type=Path)
    comp.add_argument("--provider", default="gemini", choices=("gemini", "fake"))
    comp.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    comp.add_argument("--state", type=Path, default=_DEFAULT_STATE)
    comp.add_argument("--only", default=None, help="この資料だけ（例: 10_sources/x.md）")
    comp.add_argument("--force", action="store_true", help="状態を無視して全資料を対象にする")
    comp.add_argument("--env-file", type=Path, default=None, help=".env のパス（既定はカレントの .env）")

    props = sub.add_parser("proposals", help="提案を一覧する")
    props.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    props.add_argument("--all", action="store_true", help="承認・却下済みも表示")

    ap = sub.add_parser("approve", help="提案を承認して vault に書き込む")
    ap.add_argument("id")
    ap.add_argument("--vault", required=True, type=Path)
    ap.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    ap.add_argument("--state", type=Path, default=_DEFAULT_STATE)
    ap.add_argument("--decisions", type=Path, default=_DEFAULT_DECISIONS)

    rj = sub.add_parser("reject", help="提案を却下する")
    rj.add_argument("id")
    rj.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    rj.add_argument("--decisions", type=Path, default=_DEFAULT_DECISIONS)
    rj.add_argument("--reason", required=True)

    ev = sub.add_parser("eval", help="評価データの作成・実行")
    ev_sub = ev.add_subparsers(dest="eval_command", required=True)

    evf = ev_sub.add_parser("fetch", help="Wikipedia からカテゴリ記事を取得する")
    evf.add_argument("--category", required=True)
    evf.add_argument("--limit", type=int, default=100)
    evf.add_argument("--out", required=True, type=Path)
    evf.add_argument("--date", default=None, type=_date_type)

    evc = ev_sub.add_parser("candidates", help="vault から正解候補を抽出する")
    evc.add_argument("--vault", required=True, type=Path)
    evc.add_argument("--out", required=True, type=Path)
    evc.add_argument("--force", action="store_true")

    evp = ev_sub.add_parser("perturb", help="正解候補に摂動を加える")
    evp.add_argument("--vault", required=True, type=Path)
    evp.add_argument("--labels", required=True, type=Path)
    evp.add_argument("--seed", type=int, default=1)
    evp.add_argument("--ratio", type=float, default=1.0)

    evr = ev_sub.add_parser("run", help="評価を実行する")
    evr.add_argument("--vault", required=True, type=Path)
    evr.add_argument("--labels", required=True, type=Path)
    evr.add_argument("--methods", default="embedding,llm,both")
    evr.add_argument("--seed", type=int, default=1)
    evr.add_argument("--provider", default="gemini", choices=("gemini", "fake"))
    evr.add_argument("--out", type=Path, default=Path("reports"))
    evr.add_argument("--env-file", type=Path, default=None)
    evr.add_argument("--date", default=None, type=_date_type)

    ui = sub.add_parser("ui", help="Streamlit 画面を起動する")
    ui.add_argument("--vault", required=True, type=Path)
    ui.add_argument("--reports", type=Path, default=Path("reports"))
    ui.add_argument("--proposals", type=Path, default=_DEFAULT_PROPOSALS)
    ui.add_argument("--state", type=Path, default=_DEFAULT_STATE)
    ui.add_argument("--decisions", type=Path, default=_DEFAULT_DECISIONS)
    ui.add_argument("--port", type=int, default=8501)
    return p


def _read_verify_stats(reports_dir: Path, date: str) -> dict:
    json_path = Path(reports_dir) / f"lint_{date}.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return data["verify"]


def _cmd_lint(args: argparse.Namespace) -> int:
    provider = None
    if args.verify != "none":
        _load_env(args.env_file)
        provider = get_provider(args.provider)
    result = run_lint(args.vault, args.reports, args.date, verify=args.verify, threshold=args.threshold, provider=provider)
    for kind in _ALL_KINDS:
        print(f"{kind}: {result.counts.get(kind, 0)}")
    if args.verify != "none":
        v = _read_verify_stats(args.reports, result.date)
        print(f"照合: method={v['method']} checked={v['checked']} llm_calls={v['llm_calls']} embed_misses={v['embed_misses']} errors={v['errors']}")
    print(f"報告: {args.vault / '90_system' / 'lint_report.md'}")
    return 1 if any(result.counts.get(k, 0) for k in _FAIL_KINDS) else 0


def _cmd_compile(args: argparse.Namespace) -> int:
    _load_env(args.env_file)
    provider = get_provider(args.provider)
    rep = run_compile(args.vault, provider, args.proposals, args.state, only=args.only, force=args.force)
    print(f"作成: {len(rep.created)}")
    for pid in rep.created:
        print(f"  {pid}")
    print(f"飛ばした: {len(rep.skipped)}")
    for rel, reason in rep.skipped:
        print(f"  {rel}: {reason}")
    print(f"inbox 未整理: {rep.inbox_count}")
    return 1 if rep.skipped else 0


def _cmd_proposals(args: argparse.Namespace) -> int:
    items = list_proposals(args.proposals, status=None if args.all else "pending")
    if not items:
        print("提案はありません")
        return 0
    for p in items:
        print(f"{p.id}  {p.status}  {p.source_rel}  pages={len(p.pages)}")
    return 0


def _cmd_approve(args: argparse.Namespace) -> int:
    written = _approve(args.vault, args.proposals, args.id, args.state, args.decisions)
    for rel in written:
        print(f"書き込み: {rel}")
    return 0


def _cmd_reject(args: argparse.Namespace) -> int:
    _reject(args.proposals, args.id, args.decisions, args.reason)
    print(f"却下: {args.id}")
    return 0


def _cmd_eval_fetch(args: argparse.Namespace) -> int:
    result = fetch_category(args.category, args.limit, args.out, args.date or _date.today().isoformat(), fetch=urlopen_json)
    print(f"取得: {len(result.written)}")
    print(f"短すぎて除外: {result.skipped_short}")
    print(f"既存のためスキップ: {result.skipped_existing}")
    print(f"ファイル名衝突で除外: {result.skipped_collision}")
    return 0


def _cmd_eval_candidates(args: argparse.Namespace) -> int:
    if args.out.exists() and not args.force:
        raise FileExistsError(f"既に存在します（--force で上書き）: {args.out}")
    rows = extract_candidates(Vault(args.vault))
    write_labels(args.out, rows)
    print(f"候補: {len(rows)}")
    return 0


def _cmd_eval_perturb(args: argparse.Namespace) -> int:
    rows = read_labels(args.labels)
    if any(r.origin == "perturbed" for r in rows):
        raise ValueError("既に摂動済みの行があります")
    added = perturb(rows, Vault(args.vault), seed=args.seed, ratio=args.ratio)
    write_labels(args.labels, rows + added)
    print(f"摂動: {len(added)}")
    return 0


def _cmd_eval_run(args: argparse.Namespace) -> int:
    methods = tuple(m.strip() for m in args.methods.split(",") if m.strip())
    if not methods:
        raise ValueError("--methods が空です")
    for m in methods:
        if m not in ("embedding", "llm", "both"):
            raise ValueError(f"未知の方式です: {m}")
    _load_env(args.env_file)
    provider = get_provider(args.provider)
    model = getattr(provider, "_model", "?")
    embed_model = getattr(provider, "_embed_model", "?")
    try:
        rep = run_eval(args.vault, args.labels, provider, methods, seed=args.seed,
                       embed_cache_path=args.out / "embed_cache.sqlite", out_dir=args.out, date=args.date,
                       provider_name=args.provider, model=model, embed_model=embed_model)
    except RuntimeError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    print(render_eval_markdown(rep))
    return 1 if any(r.errors > 0 for r in rep.results) else 0


_EVAL_COMMANDS = {"fetch": _cmd_eval_fetch, "candidates": _cmd_eval_candidates,
                   "perturb": _cmd_eval_perturb, "run": _cmd_eval_run}


def _cmd_eval(args: argparse.Namespace) -> int:
    return _EVAL_COMMANDS[args.eval_command](args)


def _streamlit_available() -> bool:
    return importlib.util.find_spec("streamlit") is not None


def _cmd_ui(args: argparse.Namespace) -> int:
    if not _streamlit_available():
        raise ConfigError("streamlit がインストールされていません（pip install 'vault-lint[ui]'）")
    app = Path(__file__).resolve().parent / "ui" / "app.py"
    env = {
        **os.environ,
        "VAULT_LINT_VAULT": str(args.vault),
        "VAULT_LINT_REPORTS": str(args.reports),
        "VAULT_LINT_PROPOSALS": str(args.proposals),
        "VAULT_LINT_STATE": str(args.state),
        "VAULT_LINT_DECISIONS": str(args.decisions),
    }
    cmd = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(args.port)]
    return subprocess.run(cmd, env=env).returncode


_COMMANDS = {"lint": _cmd_lint, "compile": _cmd_compile, "proposals": _cmd_proposals,
             "approve": _cmd_approve, "reject": _cmd_reject, "eval": _cmd_eval, "ui": _cmd_ui}


def main(argv: list[str] | None = None) -> int:
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        args = _build_parser().parse_args(argv)
        return _COMMANDS[args.command](args)
    except (FileNotFoundError, FileExistsError, PermissionError, ValueError, OSError, ConfigError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"予期しないエラー: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
