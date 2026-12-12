from __future__ import annotations

import itertools
import json
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

from brain.db import ROOT
from brain.extract import Draft, conf_of, ws
from brain.livefacts import _line, _obs
from brain.ontology import RANK_DOES, fact_key, fact_value, norm_entity, norm_obj, source_type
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
    con: sqlite3.Connection, a: int, b: int, rule: str, winner: int | None, note: str
) -> None:  # fmt: skip
    con.execute(
        "INSERT INTO conflict(fact_a, fact_b, rule_applied, winner, note) VALUES (?,?,?,?,?)",
        (a, b, rule, winner, note),
    )


def import_doc_conflicts(
    con: sqlite3.Connection, release: str, path: Path = DOC_CONFLICTS
) -> dict[str, Any]:  # fmt: skip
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
        conflict_row(con, fd, fa, RULE_IMPORT, fa, note)
        con.execute("UPDATE fact SET status = 'conflicted' WHERE id = ?", (fd,))
        out.append({"id": cid, "doc_fact": fd, "app_fact": fa, "doc_evidence": [s for s, _ in doc_ev],
                    "app_evidence": app_ids, "quote": rows[0]["quote"]})  # fmt: skip
    return {"imported": sum(1 for o in out if "skipped" not in o), "items": out}


def detect(con: sqlite3.Connection, release: str) -> dict[str, int]:
    facts = con.execute(
        "SELECT id, subj, pred, obj FROM fact WHERE valid_from = ?", (release,)
    ).fetchall()  # fmt: skip
    types: dict[int, set[str]] = defaultdict(set)
    for fid, sid in con.execute(
        "SELECT e.fact_id, e.source_id FROM fact_evidence e JOIN fact f ON f.id = e.fact_id "
        "WHERE f.valid_from = ?", (release,)
    ):  # fmt: skip
        types[fid].add(source_type(sid))
    groups: dict[tuple[str, str], list[tuple[int, str, str]]] = defaultdict(list)
    for fid, subj, pred, obj in facts:
        k = fact_key(pred, subj, obj)
        if k:
            groups[k].append((fid, pred, fact_value(pred, obj)))
    existing = {frozenset((a, b)) for a, b in con.execute("SELECT fact_a, fact_b FROM conflict")}
    stats = {"pairs": 0, "same_types_skipped": 0, "with_winner": 0, "ties": 0}
    lost: set[int] = set()
    for (subj, key), members in groups.items():
        for (a, pred, va), (b, _, vb) in itertools.combinations(members, 2):
            if va == vb or frozenset((a, b)) in existing:
                continue
            ta, tb = types[a], types[b]
            if ta == tb:
                stats["same_types_skipped"] += 1
                continue
            ra, rb = rank(ta, pred), rank(tb, pred)
            rule = RULE_INTENDED if pred == "intended_behavior" else RULE_DOES
            note = f"{subj} / {key}: {va!r} from {sorted(ta)} vs {vb!r} from {sorted(tb)}"
            stats["pairs"] += 1
            if ra == rb:
                conflict_row(con, a, b, RULE_TIE, None, note)
                lost |= {a, b}
                stats["ties"] += 1
            else:
                win, lose = (a, b) if ra < rb else (b, a)
                conflict_row(con, a, b, rule, win, note)
                lost.add(lose)
                stats["with_winner"] += 1
    for fid in lost:
        con.execute("UPDATE fact SET status = 'conflicted' WHERE id = ?", (fid,))
    return stats


def run(con: sqlite3.Connection, release: str) -> dict[str, Any]:
    """Idempotent: drop this release's conflict rows, reset statuses, recompute."""
    ids = [r[0] for r in con.execute("SELECT id FROM fact WHERE valid_from = ?", (release,))]
    for i in ids:
        con.execute("DELETE FROM conflict WHERE fact_a = ? OR fact_b = ?", (i, i))
    con.execute("UPDATE fact SET status = 'current' WHERE valid_from = ?", (release,))
    imp = import_doc_conflicts(con, release)
    det = detect(con, release)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM conflict").fetchone()[0]
    return {"import": imp, "detect": det, "conflict_rows": n}
