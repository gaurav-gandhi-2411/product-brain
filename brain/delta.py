from __future__ import annotations

import difflib
import json
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

from brain import slice as sl
from brain.db import ROOT, load_yaml
from brain.redact import mask

KINDS = ("doc", "code", "test", "ui", "shot", "issue", "pr")
TITLES = {
    "doc": "doc sections", "code": "code symbols", "test": "tests", "ui": "ui observations",
    "shot": "screenshots", "issue": "issues", "pr": "pull requests",
}  # fmt: skip
TOP = 15
OUT_JSON = ROOT / "out" / "delta_R1_R2.json"
OUT_MD = ROOT / "docs" / "delta_r1_r2.md"


def kind_of(key: str) -> str:
    return key.split(":", 1)[0]


def load(con: sqlite3.Connection, release: str) -> dict[str, tuple[str, str]]:
    rows = con.execute(
        "SELECT source_key, node_id, content_hash FROM source_version WHERE release = ?",
        (release,),
    )
    return {k: (n, h) for k, n, h in rows}


def classify(
    old: dict[str, tuple[str, str]], new: dict[str, tuple[str, str]],
) -> dict[str, dict[str, list[str]]]:  # fmt: skip
    """Per kind: keys that are unchanged, changed, added or removed between two releases."""
    out: dict[str, dict[str, list[str]]] = {
        k: {"unchanged": [], "changed": [], "added": [], "removed": []} for k in KINDS
    }
    for key in sorted(old.keys() | new.keys()):
        kind = kind_of(key)
        if kind not in out:
            continue
        if key not in new:
            out[kind]["removed"].append(key)
        elif key not in old:
            out[kind]["added"].append(key)
        elif old[key][1] == new[key][1]:
            out[kind]["unchanged"].append(key)
        else:
            out[kind]["changed"].append(key)
    return out


def _text(con: sqlite3.Connection, release: str, sid: str) -> str:
    r = con.execute(
        "SELECT text FROM text_fts WHERE release = ? AND source_id = ? LIMIT 1", (release, sid)
    ).fetchone()
    return str(r[0]) if r else ""


def churn(a: str, b: str) -> int:
    """Lines that differ. One-line sources (observations) count as 1 when they differ."""
    d = difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
    return sum(1 for ln in d if ln[:1] in "+-" and not ln.startswith(("+++", "---")))


def top_changed(
    con: sqlite3.Connection, keys: list[str], old: dict[str, tuple[str, str]],
    new: dict[str, tuple[str, str]], frm: str, to: str,
) -> list[dict[str, Any]]:  # fmt: skip
    rows = []
    for k in keys:
        a, b = _text(con, frm, old[k][0]), _text(con, to, new[k][0])
        rows.append({"key": k, "from": old[k][0], "to": new[k][0], "lines": churn(a, b),
                     "chars": abs(len(a) - len(b))})  # fmt: skip
    rows.sort(key=lambda r: (-r["lines"], -r["chars"], r["key"]))
    return rows[:TOP]


def top_added(
    con: sqlite3.Connection, keys: list[str], new: dict[str, tuple[str, str]], to: str,
) -> list[dict[str, Any]]:  # fmt: skip
    rows = [{"key": k, "to": new[k][0], "chars": len(_text(con, to, new[k][0]))} for k in keys]
    rows.sort(key=lambda r: (-r["chars"], r["key"]))
    return rows[:TOP]


def mark_nodes(
    con: sqlite3.Connection, res: dict[str, dict[str, list[str]]],
    old: dict[str, tuple[str, str]], new: dict[str, tuple[str, str]],
) -> None:  # fmt: skip
    """Tag each R2 node with its delta class and R1 twin so extraction can skip unchanged ones."""
    for kind in KINDS:
        for cls in ("unchanged", "changed", "added"):
            for k in res[kind][cls]:
                twin = old[k][0] if k in old else None
                con.execute(
                    "UPDATE node SET attrs = json_set(attrs, '$.delta', ?, '$.r1_id', ?) "
                    "WHERE id = ?",
                    (cls, twin, new[k][0]),
                )
    con.commit()


def git_summary(frm_tag: str, to_tag: str, frm: str, to: str) -> dict[str, Any]:
    """git diff -M over the slice. Both names go in the pathspec so renames pair up."""
    cfg = load_yaml("slice.yaml")
    paths = sorted({*sl.code_paths(frm), *sl.code_paths(to), *sl.test_paths(frm),
                    *sl.test_paths(to), *cfg["code"]})  # fmt: skip
    clone = cfg["upstream_clone"]

    def git(*a: str) -> str:
        return subprocess.run(
            ["git", "-C", clone, "diff", "-M", *a, frm_tag, to_tag, "--", *paths],
            check=True, capture_output=True, text=True, encoding="utf-8",
        ).stdout  # fmt: skip

    status = git("--name-status").splitlines()
    counts: dict[str, int] = {}
    for ln in status:
        c = ln.split("\t", 1)[0][:1]
        counts[c] = counts.get(c, 0) + 1
    num = []
    for ln in git("--numstat").splitlines():
        a, d, name = ln.split("\t", 2)
        if a != "-":
            num.append((int(a) + int(d), int(a), int(d), name))
    num.sort(key=lambda t: (-t[0], t[3]))
    return {
        "summary": git("--shortstat").strip(),
        "status_counts": counts,
        "deleted": [ln.split("\t", 1)[1] for ln in status if ln.startswith("D")],
        "renamed": [
            ln.split("\t", 1)[1].replace("\t", " -> ") for ln in status if ln.startswith("R")
        ][:TOP],
        "top_churn": [{"path": n, "added": a, "deleted": d} for _, a, d, n in num[:TOP]],
        "paths_in_pathspec": len(paths),
    }


def run(
    con: sqlite3.Connection, frm: str, to: str, out_json: Path = OUT_JSON, out_md: Path = OUT_MD,
) -> dict[str, Any]:  # fmt: skip
    old, new = load(con, frm), load(con, to)
    res = classify(old, new)
    kinds: dict[str, Any] = {}
    for kind in KINDS:
        r = res[kind]
        kinds[kind] = {
            **{c: len(r[c]) for c in r},
            "top_changed": top_changed(con, r["changed"], old, new, frm, to),
            "top_added": top_added(con, r["added"], new, to),
            "removed_keys": r["removed"][:60],
        }
        if kind in ("issue", "pr"):
            # R1 items are not re-searched for R2, so "removed" would only mean "outside the window"
            kinds[kind].update(outside_window=len(r["removed"]), removed=0, removed_keys=[])
    mark_nodes(con, res, old, new)
    tags = load_yaml("releases.yaml")
    git = git_summary(tags[frm]["tag"], tags[to]["tag"], frm, to)
    doc = {"from": frm, "to": to, "kinds": kinds, "git": git,
           "unchanged_pairs": {k: [old[k][0], new[k][0]] for kind in KINDS
                               for k in res[kind]["unchanged"]}}  # fmt: skip
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(mask(json.dumps(doc, indent=1)), encoding="utf-8")
    out_md.write_text(mask(render_md(doc)), encoding="utf-8")
    return kinds


def _short(key: str, n: int = 110) -> str:
    return key if len(key) <= n else key[: n - 3] + "..."


def render_md(doc: dict[str, Any]) -> str:
    out = [f"# Delta {doc['from']} to {doc['to']}", ""]
    intro = (
        "Counts come from `source_version`: a source is unchanged when its key and content "
        "hash match in both releases (see D7). Screenshots and observations are hashed after "
        "times, random ids and JSON spacing are removed."
    )
    out += [intro, ""]
    out += ["| Kind | Unchanged | Changed | Added | Removed |", "|---|---|---|---|---|"]
    tot = dict.fromkeys(("unchanged", "changed", "added", "removed"), 0)
    for kind in KINDS:
        k = doc["kinds"][kind]
        out.append(f"| {TITLES[kind]} | {k['unchanged']} | {k['changed']} | {k['added']} | "
                   f"{k['removed']} |")  # fmt: skip
        for c in tot:
            tot[c] += k[c]
    out.append(f"| total | {tot['unchanged']} | {tot['changed']} | {tot['added']} | "
               f"{tot['removed']} |")  # fmt: skip
    out += [
        "",
        (
            "Issues and PRs: added means found in the 2026-07-26 to 2026-09-19 window and not "
            "stored for R1. Removed is always 0 for them: the "
            f"{doc['kinds']['issue'].get('outside_window', 0)} issues and "
            f"{doc['kinds']['pr'].get('outside_window', 0)} PRs of R1 are outside the R2 "
            "window, not gone. Changed means the same number with a different state or text."
        ),
        "",
    ]
    for kind in KINDS:
        k = doc["kinds"][kind]
        out += [f"## {TITLES[kind]}", ""]
        if k["top_changed"]:
            out += [
                f"Top {len(k['top_changed'])} changed (by differing lines, then size change):",
                "",
            ]
            out += [f"- `{_short(r['key'])}` ({r['lines']} lines)" for r in k["top_changed"]]
            out.append("")
        if k["top_added"]:
            out += [f"Top {len(k['top_added'])} added (by size):", ""]
            out += [f"- `{_short(r['key'])}` ({r['chars']} chars)" for r in k["top_added"]]
            out.append("")
        if k["removed_keys"]:
            out += [f"Removed ({k['removed']}, first {len(k['removed_keys'])}):", ""]
            out += [f"- `{_short(x)}`" for x in k["removed_keys"][:TOP]]
            out.append("")
    g = doc["git"]
    out += ["## git diff -M over the slice paths", "", f"`{g['summary']}`", "",
            f"Name-status counts: {g['status_counts']} over {g['paths_in_pathspec']} paths.", ""]  # fmt: skip
    out += ["Deleted: " + (", ".join(f"`{p}`" for p in g["deleted"]) or "none"), ""]
    out += ["Renames (first 15):", ""] + [f"- `{p}`" for p in g["renamed"]] + [""]
    out += ["Largest churn:", ""]
    out += [f"- `{r['path']}` +{r['added']} -{r['deleted']}" for r in g["top_churn"]]
    out.append("")
    return "\n".join(out)
