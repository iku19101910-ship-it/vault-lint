from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from vault_lint.compile.parse import sanitize_filename

API = "https://ja.wikipedia.org/w/api.php"
USER_AGENT = "vault-lint/0.1 (https://github.com/iku19101910-ship-it/vault-lint)"
MIN_CHARS = 500
_HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")

Fetch = Callable[[dict], dict]


def urlopen_json(params: dict) -> dict:
    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    req = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_category_members(category: str, limit: int, fetch: Fetch = urlopen_json) -> list[str]:
    titles: list[str] = []
    params = {"action": "query", "list": "categorymembers", "cmtitle": f"Category:{category}",
              "cmtype": "page", "cmnamespace": "0", "cmlimit": "50"}
    while len(titles) < limit:
        data = fetch(params)
        for m in data.get("query", {}).get("categorymembers", []):
            titles.append(m["title"])
            if len(titles) >= limit:
                break
        cont = data.get("continue", {}).get("cmcontinue")
        if not cont or len(titles) >= limit:
            break
        params = {**params, "cmcontinue": cont}
    return titles[:limit]


def fetch_extract(title: str, fetch: Fetch = urlopen_json) -> tuple[str, str]:
    data = fetch({"action": "query", "prop": "extracts", "explaintext": "1",
                  "exsectionformat": "wiki", "titles": title})
    pages = data.get("query", {}).get("pages", [])
    if not pages or "extract" not in pages[0]:
        raise ValueError(f"本文を取得できませんでした: {title}")
    return pages[0]["extract"], pages[0].get("title", title)


def _convert_headings(text: str) -> str:
    out = []
    for line in text.split("\n"):
        m = _HEADING.match(line.strip())
        if m:
            level = min(len(m.group(1)), 6)
            out.append(f"{'#' * level} {m.group(2)}")
            out.append("")  # 見出しの直後を空行にして段落分割で見出しと本文が混ざらないようにする
        else:
            out.append(line)
    return "\n".join(out)


def article_to_markdown(title: str, text: str, url: str, retrieved: str) -> str:
    fm = (
        "---\n"
        "type: source\n"
        "status: reviewed\n"
        f"created: {retrieved}\n"
        f"updated: {retrieved}\n"
        "sources: []\n"
        "tags: [wikipedia, 機械学習]\n"
        f"source_url: {url}\n"
        "license: CC BY-SA 4.0\n"
        f"retrieved: {retrieved}\n"
        "---\n"
    )
    body = _convert_headings(text.strip())
    return f"{fm}# {title}\n\n{body}\n"


def fetch_category(category: str, limit: int, out_dir: Path, retrieved: str, fetch: Fetch = urlopen_json) -> list[Path]:
    sources = Path(out_dir) / "10_sources"
    sources.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for title in list_category_members(category, limit, fetch=fetch):
        path = sources / f"{sanitize_filename(title)}.md"
        if path.exists():
            continue
        text, canonical = fetch_extract(title, fetch=fetch)
        if len(text) < MIN_CHARS:
            continue
        url = "https://ja.wikipedia.org/wiki/" + urllib.parse.quote(canonical.replace(" ", "_"))
        path.write_text(article_to_markdown(canonical, text, url, retrieved), encoding="utf-8")
        written.append(path)
    return written
