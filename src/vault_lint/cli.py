from __future__ import annotations

import argparse
import sys
from datetime import date as _date
from pathlib import Path

from vault_lint.lint.runner import run_lint

_ALL_KINDS = ("uncited", "broken_citation", "broken_link", "ambiguous_link", "orphan", "duplicate", "parse_error", "cited")
_FAIL_KINDS = ("uncited", "broken_citation", "broken_link", "ambiguous_link", "parse_error")


def _date_type(value: str) -> str:
    _date.fromisoformat(value)
    return value


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vault-lint", description="Obsidian Vault の健全性を点検する")
    sub = p.add_subparsers(dest="command", required=True)
    lint = sub.add_parser("lint", help="出典・構造の点検を実行する")
    lint.add_argument("--vault", required=True, type=Path, help="vault のルート")
    lint.add_argument("--reports", type=Path, default=Path("reports"), help="JSON 報告の出力先")
    lint.add_argument("--date", default=None, type=_date_type, help="報告日 YYYY-MM-DD（既定は今日）")
    return p


def _cmd_lint(args: argparse.Namespace) -> int:
    result = run_lint(args.vault, args.reports, args.date)
    for kind in _ALL_KINDS:
        print(f"{kind}: {result.counts.get(kind, 0)}")
    print(f"報告: {args.vault / '90_system' / 'lint_report.md'}")
    return 1 if any(result.counts.get(k, 0) for k in _FAIL_KINDS) else 0


def main(argv: list[str] | None = None) -> int:
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        args = _build_parser().parse_args(argv)
        return _cmd_lint(args)
    except (FileNotFoundError, PermissionError, ValueError, OSError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
