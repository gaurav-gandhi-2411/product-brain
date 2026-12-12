from __future__ import annotations

import re
import sqlite3
import subprocess
from pathlib import Path

from brain import slice as slice_
from brain.db import ROOT, add_source, clear_kind, load_yaml
from brain.ingest.gitsrc import materialize

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def fetch_page(repo: str, sha: str, path: str, dest: Path) -> str:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(
            ["gh", "api", f"repos/{repo}/contents/{path}?ref={sha}",
             "-H", "Accept: application/vnd.github.raw"],
            check=True, capture_output=True,
        )  # fmt: skip
        dest.write_bytes(r.stdout)
    return dest.read_text(encoding="utf-8")


def clean_mdx(text: str) -> tuple[str, str]:
    """Return (frontmatter title, body without frontmatter and JSX noise)."""
    title = ""
    m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if m:
        t = re.search(r"^title:\s*[\"']?(.*?)[\"']?\s*$", m.group(1), re.MULTILINE)
        title = t.group(1) if t else ""
        text = text[m.end() :]
    out: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence:
            out.append(line)
            continue
        if re.match(r"^\s*(import|export)\s", line):
            continue
        line = re.sub(r"</?[A-Z][A-Za-z0-9.]*[^>]*?/?>", "", line)  # JSX components only
        out.append(line)
    return title, "\n".join(out)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "section"


def split_sections(body: str, page_title: str) -> list[tuple[str, str]]:
    """Split on headings outside code fences. Returns (heading, text) pairs."""
    secs: list[tuple[str, list[str]]] = [(page_title or "intro", [])]
    in_fence = False
    for line in body.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
        m = None if in_fence else HEADING.match(line)
        if m:
            secs.append((m.group(2), []))
        else:
            secs[-1][1].append(line)
    res = []
    for h, lines in secs:
        t = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
        if t:
            res.append((h, t))
    return res


def _add_page(
    con: sqlite3.Connection, release: str, page: str, title: str, body: str,
) -> int:  # fmt: skip
    n = 0
    seen: dict[str, int] = {}
    for h, t in split_sections(body, title):
        s = slug(h)
        seen[s] = seen.get(s, 0) + 1
        if seen[s] > 1:
            s = f"{s}-{seen[s]}"
        add_source(
            con, source_id=f"doc:{release}:{page}#{s}", release=release, kind="doc",
            path=page, title=f"{title or page} > {h}", text=t,
            attrs={"page_title": title, "heading": h},
        )  # fmt: skip
        n += 1
    return n


def repo_doc_body(path: str, text: str, stop: str) -> str:
    """Markdown from the upstream repo. The changelog is cut at `stop`, link targets dropped."""
    if path == "CHANGELOG.md":
        keep: list[str] = []
        for ln in text.splitlines():
            if ln.startswith(stop):
                break
            keep.append(ln)
        text = "\n".join(keep)
        text = re.sub(r"\]\([^)\s]*\)", "]", text)  # version headings carry long compare urls
    return text


def run(con: sqlite3.Connection, release: str) -> dict[str, int]:
    cfg = load_yaml("slice.yaml")
    rel = load_yaml("releases.yaml")[release]
    raw = ROOT / "data" / "raw" / f"docs_{release}"
    clear_kind(con, release, "doc")
    n = pages = 0
    for page in slice_.doc_pages(release):
        text = fetch_page(cfg["docs_repo"], rel["docs_sha"], cfg["docs_prefix"] + page, raw / page)
        title, body = clean_mdx(text)
        pages += 1
        n += _add_page(con, release, page, title, body)
    repo = slice_.repo_docs(release)
    stop = cfg.get(release, {}).get("changelog_stop", "")
    for path, (_, text) in (materialize(rel["tag"], release, repo) if repo else {}).items():
        pages += 1
        n += _add_page(con, release, path, "", repo_doc_body(path, text, stop))
    con.commit()
    return {"doc_pages": pages, "doc_sections": n, "repo_docs": len(repo)}
