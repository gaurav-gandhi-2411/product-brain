from __future__ import annotations

import itertools
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

from brain import asof
from brain.db import ROOT
from brain.extract import Draft, conf_of, ws
from brain.livefacts import _line, _obs
from brain.ontology import (
    RANK_DOES,
    fact_key,
    fact_value,
    norm_entity,
    norm_obj,
    source_type,
    split_keyed,
)
from brain.redact import mask

RANK_INTENDED = ["docs", "issue", "test", "code", "ui", "live"]  # what the project says it wants
RULE_DOES = "does: live > ui > test > code > docs > issue"
RULE_INTENDED = "intended: docs and maintainer statements win"
RULE_TIE = "equal rank: no winner, both conflicted"
RULE_IMPORT = "doc-vs-app: ui observation beats docs"
DOC_CONFLICTS = ROOT / "data" / "raw" / "doc_conflicts_R1.json"

# C-id -> (doc-side fact, app-side fact). Both are written from the capture notes in
# docs/live_r1.md, the quote and the evidence ids come from doc_conflicts_R1.json.
IMPORT_MAP: dict[str, tuple[tuple[str, str, str], tuple[str, str, str]]] = {
    "C1": (("public", "can_be_disabled_in", "instance settings: yes"),
           ("public", "can_be_disabled_in", "instance settings: no")),
    "C2": (("instance", "registration_default", "disabled"),
           ("instance", "registration_default", "open")),
    "C3": (("share link", "share_link_exposes", "attachments to anonymous viewers via signed urls"),
           ("share page", "attachment_access_rule",
            "attachment requests from the share page carry no share_token and get 401 for guest")),
    "C5": (("private memo", "visible_to", "non-owner: no"),
           ("private memo", "visible_to", "admin via minted share link: yes")),
    "C6": (("open image", "ui_control_exists_at", "share section: yes"),
           ("open image", "ui_control_exists_at", "share section: no")),
}  # fmt: skip


def rank(types: set[str], pred: str) -> int:
    order = RANK_INTENDED if pred == "intended_behavior" else RANK_DOES
    return min(order.index(t) for t in types)


def get_or_create(
    con: sqlite3.Connection, release: str, d: Draft, created_by: str
) -> int:  # fmt: skip
    """Reuse a fact with the same triple, add evidence rows it lacks, refresh confidence."""
    row = con.execute(
        "SELECT id FROM fact WHERE valid_from = ? AND subj = ? AND pred = ? AND obj = ?",
        (release, d.subj, d.pred, d.obj),
    ).fetchone()
    if row is None:
        cur = con.execute(
            "INSERT INTO fact(subj, pred, obj, confidence, valid_from, valid_to, status, "
            "created_by) VALUES (?,?,?,?,?,NULL,'current',?)",
            (d.subj, d.pred, d.obj, conf_of(d.evidence), release, created_by),
        )  # fmt: skip
        fid = int(cur.lastrowid or 0)
    else:
        fid = int(row[0])
    have = {(r[0], r[1]) for r in con.execute(
        "SELECT source_id, span FROM fact_evidence WHERE fact_id = ?", (fid,))}  # fmt: skip
    for s, sp in d.evidence:
        if (s, sp) not in have:
            con.execute("INSERT INTO fact_evidence VALUES (?,?,?)", (fid, s, sp))
    allev = [(r[0], r[1]) for r in con.execute(
        "SELECT source_id, span FROM fact_evidence WHERE fact_id = ?", (fid,))]  # fmt: skip
    con.execute("UPDATE fact SET confidence = ? WHERE id = ?", (conf_of(allev), fid))
    return fid


def canon_draft(triple: tuple[str, str, str], evidence: list[tuple[str, str]]) -> Draft:
    """The import map is written in plain words, so it goes through the same entity map."""
    s, p, o = triple
    return Draft(norm_entity(s), p, norm_obj(p, o), evidence)


def find_doc_section(con: sqlite3.Connection, release: str, doc: str, quote: str) -> str | None:
    q = ws(quote)
    for sid, text in con.execute(
        "SELECT source_id, text FROM text_fts WHERE release = ? AND kind = 'doc' "
        "AND source_id LIKE ?", (release, f"doc:{release}:{doc}#%"),
    ):  # fmt: skip
        if q in ws(text):
            return str(sid)
    return None


def conflict_row(
    con: sqlite3.Connection, a: int, b: int, rule: str, winner: int | None, note: str,
    release: str,
) -> None:  # fmt: skip
    con.execute(
        "INSERT INTO conflict(fact_a, fact_b, rule_applied, winner, note, release) "
        "VALUES (?,?,?,?,?,?)",
        (a, b, rule, winner, note, release),
    )


def import_doc_conflicts(
    con: sqlite3.Connection, release: str, path: Path | None = None
) -> dict[str, Any]:  # fmt: skip
    path = path or DOC_CONFLICTS.with_name(f"doc_conflicts_{release}.json")  # only R1 has one
    if not path.exists():
        return {"imported": 0, "missing_file": True}
    items = json.loads(path.read_text(encoding="utf-8"))
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        grouped[it["id"].split(":", 1)[0]].append(it)
    obs = _obs(con, release)
    out: list[dict[str, Any]] = []
    for cid, rows in sorted(grouped.items()):
        if cid not in IMPORT_MAP:
            continue
        doc_t, app_t = IMPORT_MAP[cid]
        doc_ev: list[tuple[str, str]] = []
        notes = []
        for r in rows:
            sid = find_doc_section(con, release, r["doc"], r["quote"])
            if sid:
                doc_ev.append((sid, ws(r["quote"])))
            notes.append(f"{r['doc']}:{r['line']}")
        app_ids = list(dict.fromkeys(e for r in rows for e in r["evidence"]))
        app_ev = [(s, _line(con, obs, s)) for s in app_ids]
        if not doc_ev:
            out.append({"id": cid, "skipped": "doc quote not found in any section"})
            continue
        fd = get_or_create(con, release, canon_draft(doc_t, doc_ev), "ingest")
        fa = get_or_create(con, release, canon_draft(app_t, app_ev), "ingest")
        note = (f"{cid} ({rows[0]['severity']}): doc says \"{mask(ws(rows[0]['quote']))}\" at "
                f"{', '.join(notes)}. Observed: {mask(rows[0]['observed'])[:300]}")  # fmt: skip
        conflict_row(con, fd, fa, RULE_IMPORT, fa, note, release)
        con.execute("UPDATE fact SET status = 'conflicted' WHERE id = ? AND status != 'retired'",
                    (fd,))  # fmt: skip
        out.append({"id": cid, "doc_fact": fd, "app_fact": fa, "doc_evidence": [s for s, _ in doc_ev],
                    "app_evidence": app_ids, "quote": rows[0]["quote"]})  # fmt: skip
    return {"imported": sum(1 for o in out if "skipped" not in o), "items": out}


_READ = re.compile(r"^read (private|protected|public) memos?: (yes|no)$")


def bridge_key(pred: str, subj: str, obj: str) -> tuple[tuple[str, str], str] | None:
    """The same claim said two ways: `admin role_can 'read private memos: no'` and
    `private memo visible_to 'admin: no'`. Returns (group key, value) so the two meet."""
    if pred == "role_can" and (m := _READ.match(obj)):
        return (subj, f"read|{m[1]}"), m[2]
    if pred == "visible_to" and subj in ("private memo", "protected memo", "public memo"):
        kv = split_keyed(obj)
        if kv:
            return (kv[0], f"read|{subj.split()[0]}"), kv[1]
    return None


def detect(con: sqlite3.Connection, release: str, bridge: bool = False) -> dict[str, int]:
    """Pairs of facts valid at the release whose evidence at that release disagrees. A fact
    retired at an earlier release is not valid here, so a change between releases is no conflict.
    bridge joins role_can and visible_to phrasings of one claim; off for R1 so its rows stay."""
    facts = asof.valid_facts(con, release)
    types = asof.types_at(con, release)
    groups: dict[tuple[str, str], list[tuple[int, str, str]]] = defaultdict(list)
    for fid, subj, pred, obj in facts:
        k = fact_key(pred, subj, obj)
        if k:
            groups[k].append((fid, pred, fact_value(pred, obj)))
        b = bridge_key(pred, subj, obj) if bridge else None
        if b:
            groups[b[0]].append((fid, pred, b[1]))
    existing = {frozenset((a, b)) for a, b in con.execute(
        "SELECT fact_a, fact_b FROM conflict WHERE release = ?", (release,))}  # fmt: skip
    stats = {"pairs": 0, "same_types_skipped": 0, "with_winner": 0, "ties": 0}
    lost: set[int] = set()
    for (subj, key), members in groups.items():
        for (a, pred, va), (b, _, vb) in itertools.combinations(members, 2):
            if va == vb or frozenset((a, b)) in existing:
                continue
            ta, tb = types.get(a, set()), types.get(b, set())
            if not ta or not tb:
                continue  # no evidence at this release means it is not a claim made here
            if ta == tb:
                stats["same_types_skipped"] += 1
                continue
            ra, rb = rank(ta, pred), rank(tb, pred)
            rule = RULE_INTENDED if pred == "intended_behavior" else RULE_DOES
            note = f"{subj} / {key}: {va!r} from {sorted(ta)} vs {vb!r} from {sorted(tb)}"
            stats["pairs"] += 1
            existing.add(frozenset((a, b)))  # a pair can sit in two groups
            if ra == rb:
                conflict_row(con, a, b, RULE_TIE, None, note, release)
                lost |= {a, b}
                stats["ties"] += 1
            else:
                win, lose = (a, b) if ra < rb else (b, a)
                conflict_row(con, a, b, rule, win, note, release)
                lost.add(lose)
                stats["with_winner"] += 1
    if asof.is_latest(con, release):  # status is one value, so only the newest release sets it
        for fid in lost:
            con.execute("UPDATE fact SET status = 'conflicted' WHERE id = ? AND status != 'retired'",
                        (fid,))  # fmt: skip
    return stats


def doc_vs_app(con: sqlite3.Connection, release: str) -> list[dict[str, Any]]:
    """Conflict rows of a release where one side rests on docs or code alone and the other on
    ui observations or tests: what the product says against what it does. No fixed ids."""
    ev: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for fid, sid, span in con.execute("SELECT fact_id, source_id, span FROM fact_evidence"):
        ev[fid].append((sid, span or ""))
    ok = asof.alive(con, release)
    out = []
    for a, b, rule, winner, note in con.execute(
        "SELECT fact_a, fact_b, rule_applied, winner, note FROM conflict WHERE release = ?",
        (release,),
    ):  # fmt: skip
        sides = []
        for fid in (a, b):
            e = [(s, sp) for s, sp in ev[fid] if s in ok]
            sides.append({"fact": fid, "types": sorted({source_type(s) for s, _ in e}),
                          "evidence": [{"source_id": s, "span": mask(sp)[:200]}
                                       for s, sp in e[:4]]})  # fmt: skip
        ta, tb = ({*x["types"]} for x in sides)
        said, did = {"docs", "code"}, {"ui", "test", "live"}
        if (ta <= said and tb & did) or (tb <= said and ta & did):
            row = {"fact_a": a, "fact_b": b, "rule": rule, "winner": winner, "note": mask(note)}
            for x, fid in zip(sides, (a, b), strict=True):
                s, p, o = con.execute(
                    "SELECT subj, pred, obj FROM fact WHERE id = ?", (fid,)).fetchone()  # fmt: skip
                x["triple"] = [s, p, mask(o)]
            out.append({**row, "sides": sides})
    return out


def run(con: sqlite3.Connection, release: str, bridge: bool = False) -> dict[str, Any]:
    """Idempotent: drop this release's conflict rows, reset statuses, recompute."""
    con.execute("DELETE FROM conflict WHERE release = ?", (release,))
    if asof.is_latest(con, release):
        ids = [f[0] for f in asof.valid_facts(con, release)]
        for k in range(0, len(ids), 500):
            part = ids[k : k + 500]
            marks = ",".join("?" * len(part))
            con.execute(f"UPDATE fact SET status = 'current' WHERE status != 'retired' "
                        f"AND id IN ({marks})", part)  # fmt: skip
    imp = import_doc_conflicts(con, release)
    det = detect(con, release, bridge)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM conflict WHERE release = ?", (release,)).fetchone()[0]
    return {"import": imp, "detect": det, "conflict_rows": n,
            "doc_vs_app": len(doc_vs_app(con, release))}  # fmt: skip
