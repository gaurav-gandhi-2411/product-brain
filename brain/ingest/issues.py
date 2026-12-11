from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import time

from brain.db import ROOT, add_source, clear_kind, load_yaml

JQ = (
    ".items[] | {number, title, state, state_reason, labels: [.labels[].name], user: .user.login,"
    " created_at, closed_at, comments, is_pr: (.pull_request != null),"
    ' merged_at: .pull_request.merged_at, body: ((.body // "") | .[0:2000])}'
)
BODY_KEYWORDS = {"visibility", "protected", "unlisted", "access mode"}
BUGGY = re.compile(r"(?i)\bbug\b|fix|error|cannot|can't|can not|not work|broken|unable")


def search(q: str, page: int) -> list[dict]:
    r = subprocess.run(
        ["gh", "api", "-X", "GET", "search/issues", "-f", f"q={q}", "-f", "per_page=100",
         "-f", f"page={page}", "-f", "sort=comments", "--jq", JQ],
        check=False, capture_output=True, text=True, encoding="utf-8",
    )  # fmt: skip
    if r.returncode != 0:
        raise RuntimeError(f"gh search failed for {q!r}: {r.stderr[:200]}")
    return [json.loads(ln) for ln in r.stdout.splitlines() if ln.strip()]


def score(it: dict, kws: list[str]) -> float:
    title = it["title"].lower()
    s = 0.0
    if any(k in title for k in kws):
        s += 2
    if any("bug" in x.lower() for x in it["labels"]) or BUGGY.search(it["title"]):
        s += 3
    if it["state"] == "closed":
        s += 2
    if it["is_pr"] and it.get("merged_at"):
        s += 1
    return s + min(it["comments"], 20) / 10  # comment count stands in for maintainer discussion


def gather(cfg: dict) -> list[dict]:
    kws = cfg["keywords"]
    cutoff = cfg["cutoff"]
    found: dict[int, dict] = {}
    for kw in kws:
        term = f'"{kw}"' if " " in kw else kw
        passes = [(f"in:title {term}", 2)]
        if kw in BODY_KEYWORDS:
            passes.append((f"in:body {term}", 1))
        for scope, pages in passes:
            for page in range(1, pages + 1):
                q = f"repo:{cfg['repo']} {scope} created:<={cutoff}"
                for it in search(q, page):
                    found.setdefault(it["number"], it)
                time.sleep(2.5)  # search API allows 30 requests a minute
    ranked = sorted(found.values(), key=lambda i: (-score(i, kws), i["number"]))
    return ranked[: cfg["cap"]]


def run(con: sqlite3.Connection, release: str) -> dict[str, int]:
    cfg = load_yaml("slice.yaml")["issues"]
    cutoff = load_yaml("releases.yaml")[release]["date"]
    cfg = {**cfg, "cutoff": str(cutoff)}
    path = ROOT / "data" / "raw" / f"issues_{release}.jsonl"
    if path.exists():
        items = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()]
    else:
        items = gather(cfg)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(i) for i in items) + "\n", encoding="utf-8")
    for kind in ("issue", "pr"):
        clear_kind(con, release, kind)
    counts = {"issue": 0, "pr": 0}
    for it in items:
        kind = "pr" if it["is_pr"] else "issue"
        closed_by_r1 = bool(it["closed_at"]) and it["closed_at"][:10] <= str(cutoff)
        state_at_release = "closed" if closed_by_r1 else "open"
        head = f"{it['title']}\nlabels: {', '.join(it['labels'])}\nstate at {release}: {state_at_release}"
        add_source(
            con, source_id=f"{'pr' if kind == 'pr' else 'issue'}:#{it['number']}",
            release=release, kind=kind, path=f"#{it['number']}", title=it["title"],
            text=f"{head}\n\n{it['body']}",
            attrs={k: it[k] for k in ("state", "state_reason", "labels", "created_at", "closed_at",
                                      "merged_at", "comments", "user")} | {"state_at_release": state_at_release},
        )  # fmt: skip
        counts[kind] += 1
    con.commit()
    return {"issues": counts["issue"], "prs": counts["pr"]}
