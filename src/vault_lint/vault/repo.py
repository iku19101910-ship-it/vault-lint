from __future__ import annotations

from pathlib import Path

from vault_lint.models import Note, Paragraph
from vault_lint.vault.frontmatter import split_frontmatter
from vault_lint.vault.lines import assert_fences_closed
from vault_lint.vault.paragraphs import split_paragraphs

_READONLY_DIR = "10_sources"
_SKIP_DIRS = {".obsidian", ".git"}


class Vault:
    LINT_FOLDERS: tuple[str, ...] = ("20_summaries", "30_entities", "40_concepts")

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        if not self.root.is_dir():
            raise FileNotFoundError(f"vault が見つかりません: {self.root}")
        self._all_md_cache: list[Path] | None = None
        self._source_paragraphs_cache: dict[str, list[Paragraph]] = {}

    def refresh(self) -> None:
        """ファイル一覧・段落キャッシュを破棄する。走査中にファイルが増減した場合に呼ぶ。"""
        self._all_md_cache = None
        self._source_paragraphs_cache = {}

    def _rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def _all_md(self) -> list[Path]:
        if self._all_md_cache is None:
            files = [
                p for p in self.root.rglob("*.md")
                if not any(part in _SKIP_DIRS for part in p.relative_to(self.root).parts)
            ]
            self._all_md_cache = sorted(files, key=lambda p: self._rel(p))
        return self._all_md_cache

    def iter_rels(self, folders: tuple[str, ...] | None = LINT_FOLDERS) -> list[str]:
        rels = [self._rel(p) for p in self._all_md()]
        if folders is not None:
            rels = [rel for rel in rels if any(rel.startswith(f + "/") for f in folders)]
        return rels

    def iter_notes(self, folders: tuple[str, ...] | None = LINT_FOLDERS) -> list[Note]:
        return [self.read_note(rel) for rel in self.iter_rels(folders)]

    def exists(self, rel: str) -> bool:
        return (self.root / rel).is_file()

    def read_note(self, rel: str) -> Note:
        path = self.root / rel
        # read_text は改行を universal newlines として正規化するため、CRLF が解析側に渡ることはない
        text = path.read_text(encoding="utf-8-sig")
        fm, body, offset = split_frontmatter(text)
        assert_fences_closed(body)
        return Note(path=path, rel=rel, frontmatter=fm, body=body, body_offset=offset)

    def resolve_link_detail(self, target: str) -> tuple[str, list[str]]:
        """リンク先を解決する。戻り値は ("ok", [rel]) / ("missing", []) / ("ambiguous", [rels...])。"""
        target = target.strip()
        candidate = target if target.endswith(".md") else target + ".md"
        if self.exists(candidate):
            return "ok", [candidate]
        stem = Path(target).name
        stem = stem[:-3] if stem.endswith(".md") else stem
        matches = sorted(self._rel(p) for p in self._all_md() if p.stem == stem)
        if len(matches) == 1:
            return "ok", matches
        if not matches:
            return "missing", []
        return "ambiguous", matches

    def resolve_link(self, target: str) -> str | None:
        status, matches = self.resolve_link_detail(target)
        return matches[0] if status == "ok" else None

    def source_paragraphs(self, source_rel: str) -> list[Paragraph]:
        if source_rel in self._source_paragraphs_cache:
            return self._source_paragraphs_cache[source_rel]
        path = self.root / source_rel
        if not path.is_file():
            raise FileNotFoundError(f"資料が見つかりません: {source_rel}")
        text = path.read_text(encoding="utf-8-sig")
        assert_fences_closed(text)
        paragraphs = split_paragraphs(text)
        self._source_paragraphs_cache[source_rel] = paragraphs
        return paragraphs

    def _resolve_writable(self, rel: str) -> Path:
        root = self.root.resolve()
        target = (root / rel).resolve()
        if not target.is_relative_to(root):
            raise PermissionError(f"vault の外には書き込めません: {rel}")
        if target.is_relative_to(root / _READONLY_DIR):
            raise PermissionError(f"{_READONLY_DIR}/ は読み取り専用です: {rel}")
        return target

    def write_note(self, rel: str, text: str) -> None:
        path = self._resolve_writable(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.refresh()
