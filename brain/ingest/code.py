from __future__ import annotations

import re
import sqlite3

from brain import slice as slice_
from brain.db import add_source, clear_kind, load_yaml
from brain.ingest.gitsrc import materialize

GO_DECL = re.compile(r"^(func|type|const|var)\b")
TS_DECL = re.compile(
    r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(function|const|interface|type|class|enum)\s+(\w+)"
)
PROTO_TOP = re.compile(r"^(message|enum|service)\s+(\w+)")
PROTO_RPC = re.compile(r"^\s{2}rpc\s+(\w+)")

VIS = re.compile(r"\b(?:Visibility_)?(PRIVATE|PROTECTED|PUBLIC)\b")
ROUTE = re.compile(r"""(?:get|post|put|patch|delete):\s*"(/[^"]*)\"""")
ACL = re.compile(r'"(/memos\.api\.v1\.[A-Za-z]+/[A-Za-z]+)"')
SHARE = re.compile(r"(?i)share.?token|shareToken|GetMemoByShare|memo_share|MemoShare")


def _back_over_comments(lines: list[str], i: int) -> int:
    while i > 0 and lines[i - 1].lstrip().startswith("//"):
        i -= 1
    return i


def go_symbol(line: str) -> str:
    m = re.match(r"^func\s+\(\s*\w*\s*\*?(\w+)(?:\[[^\]]*\])?\)\s*(\w+)", line)
    if m:
        return f"{m.group(1)}.{m.group(2)}"
    m = re.match(r"^func\s+(\w+)", line)
    if m:
        return m.group(1)
    m = re.match(r"^type\s+(\w+)", line)
    if m:
        return m.group(1)
    m = re.match(r"^(const|var)\s+(\w+)", line)
    if m:
        return m.group(2)
    return ""  # const ( ... ) and var ( ... ) blocks get a line-based name


def _chunk_at(lines: list[str], starts: list[tuple[int, str]]) -> list[tuple[str, str, int]]:
    starts = sorted(starts)
    res = []
    for k, (i, sym) in enumerate(starts):
        begin = _back_over_comments(lines, i)
        if k > 0:
            begin = max(begin, starts[k - 1][0] + 1)
        end = len(lines)
        if k + 1 < len(starts):
            end = _back_over_comments(lines, starts[k + 1][0])
        res.append((sym, "\n".join(lines[begin:end]).rstrip(), begin + 1))
    return res


def chunk_go(text: str) -> list[tuple[str, str, int]]:
    lines = text.splitlines()
    starts = []
    for i, ln in enumerate(lines):
        if GO_DECL.match(ln):
            starts.append((i, go_symbol(ln) or f"{ln.split()[0]}_block_L{i + 1}"))
    return _chunk_at(lines, starts)


def chunk_ts(text: str) -> list[tuple[str, str, int]]:
    lines = text.splitlines()
    starts = [(i, m.group(2)) for i, ln in enumerate(lines) if (m := TS_DECL.match(ln))]
    return _chunk_at(lines, starts)


def chunk_proto(text: str) -> list[tuple[str, str, int]]:
    lines = text.splitlines()
    starts: list[tuple[int, str]] = []
    svc = ""
    in_svc = False
    for i, ln in enumerate(lines):
        m = PROTO_TOP.match(ln)
        if m:
            in_svc = m.group(1) == "service"
            svc = m.group(2)
            if not in_svc:
                starts.append((i, m.group(2)))
        elif in_svc and (r := PROTO_RPC.match(ln)):
            starts.append((i, f"{svc}.{r.group(1)}"))
    # a message that follows the last rpc ends the rpc chunk because it is itself a start
    chunks = _chunk_at(lines, starts)
    # rpc chunks run to the next start; cut at the closing brace of the service
    out = []
    for sym, body, ln in chunks:
        if "." in sym:
            body = re.split(r"\n\}\s*\n", body + "\n", maxsplit=1)[0].rstrip()
        out.append((sym, body, ln))
    return out


def hints(text: str) -> dict[str, list[str]]:
    h = {
        "visibility": sorted(set(VIS.findall(text))),
        "routes": sorted(set(ROUTE.findall(text))),
        "acl": sorted(set(ACL.findall(text))),
        "share": sorted({m.group(0) for m in SHARE.finditer(text)})[:8],
    }
    return {k: v for k, v in h.items() if v}


def chunker_for(path: str):
    if path.endswith(".go"):
        return chunk_go
    if path.endswith(".proto"):
        return chunk_proto
    return chunk_ts


def run(con: sqlite3.Connection, release: str) -> dict[str, int]:
    tag = load_yaml("releases.yaml")[release]["tag"]
    files = materialize(tag, release, slice_.code_paths(release))
    clear_kind(con, release, "code")
    n = 0
    for path, (sha, text) in files.items():
        used: dict[str, int] = {}
        for sym, body, line in chunker_for(path)(text):
            used[sym] = used.get(sym, 0) + 1
            uniq = sym if used[sym] == 1 else f"{sym}~{used[sym]}"
            add_source(
                con, source_id=f"code:{release}:{path}@{sha[:7]}#{uniq}", release=release,
                kind="code", path=path, title=f"{path} {sym}", text=body,
                attrs={"blob_sha": sha, "symbol": sym, "line": line, "hints": hints(body)},
            )  # fmt: skip
            n += 1
    con.commit()
    return {"code_files": len(files), "code_chunks": n}
