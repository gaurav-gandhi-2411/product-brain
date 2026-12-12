from __future__ import annotations

import re
import sqlite3

from brain import slice as slice_
from brain.db import add_source, clear_kind, load_yaml
from brain.ingest.gitsrc import materialize

FUNC = re.compile(r"^func\s+(Test\w+)\s*\(", re.MULTILINE)
SUBTEST = re.compile(r't\.Run\(\s*"([^"]+)"')
EXPECT = re.compile(
    r"(require\.|assert\.|t\.(Error|Errorf|Fatal|Fatalf)\(|\bexpect\w*|\bwant\w*\s*[:=])"
)


def split_tests(text: str) -> list[tuple[str, str]]:
    ms = list(FUNC.finditer(text))
    res = []
    for k, m in enumerate(ms):
        end = ms[k + 1].start() if k + 1 < len(ms) else len(text)
        res.append((m.group(1), text[m.start() : end]))
    return res


def summarize(name: str, body: str) -> str:
    subs = SUBTEST.findall(body)
    lines = [ln.strip() for ln in body.splitlines() if EXPECT.search(ln)]
    parts = [name]
    if subs:
        parts.append("subtests: " + "; ".join(subs))
    parts.extend(lines[:60])  # TODO: cap is arbitrary; long table tests lose later asserts
    return "\n".join(parts)


def run(con: sqlite3.Connection, release: str) -> dict[str, int]:
    tag = load_yaml("releases.yaml")[release]["tag"]
    files = materialize(tag, release, slice_.test_paths(release))
    clear_kind(con, release, "test")
    n = 0
    for path, (sha, text) in files.items():
        for name, body in split_tests(text):
            add_source(
                con, source_id=f"test:{release}:{path}#{name}", release=release, kind="test",
                path=path, title=f"{path} {name}", text=summarize(name, body),
                attrs={"blob_sha": sha, "symbol": name},
            )  # fmt: skip
            n += 1
    con.commit()
    return {"test_files": len(files), "test_funcs": n}
