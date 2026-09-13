from __future__ import annotations

import argparse
import json
import sys
from datetime import date as _date
from pathlib import Path

from vault_lint.compile.apply import approve as _approve
from vault_lint.compile.apply import reject as _reject
from vault_lint.compile.proposals import list_proposals
from vault_lint.compile.runner import run_compile
from vault_lint.lint.runner import run_lint
from vault_lint.lint.verify import DEFAULT_THRESHOLD
from vault_lint.llm.provider import ConfigError, get_provider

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


_COMMANDS = {"lint": _cmd_lint, "compile": _cmd_compile, "proposals": _cmd_proposals,
             "approve": _cmd_approve, "reject": _cmd_reject}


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
