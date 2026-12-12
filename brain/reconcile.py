from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from typing import Any

from brain import asof
from brain.extract import Draft, insert_draft

Triple = tuple[str, str, str]


def twins(con: sqlite3.Connection, release: str) -> dict[str, str]:
    """R1 node id -> its R2 node, for sources whose text did not change."""
    rows = con.execute(
        "SELECT json_extract(attrs, '$.r1_id'), id FROM node WHERE type = 'Source' "
        "AND json_extract(attrs, '$.release') = ? AND json_extract(attrs, '$.delta') = 'unchanged'",
        (release,),
    )
    return {a: b for a, b in rows if a}


def extend_unchanged(con: sqlite3.Connection, release: str) -> dict[str, int]:
    """Evidence on an unchanged source also holds at the new release: point a row at the twin,
    same span. The old row stays, so as-of questions for the old release still see it."""
    prev = asof.previous(release)
    if prev is None:
        return {"rows": 0, "facts": 0}
    tw = twins(con, release)
    live = {r[0] for r in con.execute(
        "SELECT id FROM fact WHERE valid_to IS NULL AND valid_from != ?", (release,))}  # fmt: skip
    rows = con.execute("SELECT fact_id, source_id, span FROM fact_evidence").fetchall()
    have = {(f, s) for f, s, _ in rows}
    facts: set[int] = set()
    n = 0
    for fid, sid, span in rows:
        twin = tw.get(sid)
        if twin and fid in live and (fid, twin) not in have:
            con.execute("INSERT INTO fact_evidence(fact_id, source_id, span) VALUES (?,?,?)",
                        (fid, twin, span))  # fmt: skip
            have.add((fid, twin))
            facts.add(fid)
            n += 1
    return {"rows": n, "facts": len(facts)}


def unsupported(con: sqlite3.Connection, release: str) -> list[int]:
    """Facts from an earlier release with no evidence source that exists at this one."""
    ok = asof.alive(con, release)
    has: set[int] = {f for f, s in con.execute("SELECT fact_id, source_id FROM fact_evidence")
                     if s in ok}  # fmt: skip
    return [r[0] for r in con.execute(
        "SELECT id FROM fact WHERE valid_to IS NULL AND valid_from != ? ORDER BY id", (release,)
    ) if r[0] not in has]  # fmt: skip


def _merge_map(con: sqlite3.Connection) -> dict[int, int]:
    return {int(o): int(n) for o, n in con.execute("SELECT old_id, new_id FROM fact_merge")}


def final_id(con: sqlite3.Connection, merged: dict[int, int], fid: int) -> int:
    """Follow canon merges to the fact that absorbed this one. A row that still exists wins:
    ids are reused after a delete, so an old merge row may name a different fact now."""
    for _ in range(20):
        if fid not in merged or con.execute("SELECT 1 FROM fact WHERE id = ?", (fid,)).fetchone():
            return fid
        fid = merged[fid]
    return fid


def triple_index(con: sqlite3.Connection, release: str) -> dict[Triple, int]:
    """Normalised triple -> fact valid at the release. Triples that canon folded into another
    fact count too, so a rerun finds the paraphrase it already merged instead of adding it again."""
    live = asof.valid_facts(con, release)
    idx: dict[Triple, int] = {}
    for fid, s, p, o in live:
        idx.setdefault((s, p, o), fid)
    ids = {f[0] for f in live}
    merged = _merge_map(con)
    for _, new, note in con.execute("SELECT old_id, new_id, class_note FROM fact_merge"):
        d = json.loads(note)
        fin = final_id(con, merged, int(new))
        if not (d.get("subj") and d.get("pred")) or fin not in ids:
            continue
        for m in d.get("members", []):
            idx.setdefault((d["subj"], d["pred"], m["obj"]), fin)
    return idx


def apply_drafts(
    con: sqlite3.Connection, drafts: list[Draft], release: str, created_by: str = "ingest"
) -> dict[str, Any]:  # fmt: skip
    """Same triple as a fact valid here: add the evidence it lacks. Otherwise a new fact."""
    idx = triple_index(con, release)
    linked: dict[int, set[str]] = defaultdict(set)
    for fid, sid in con.execute("SELECT fact_id, source_id FROM fact_evidence"):
        linked[fid].add(sid)
    extended: list[int] = []
    new: list[int] = []
    for d in drafts:
        key = (d.subj, d.pred, d.obj)
        fid = idx.get(key)
        if fid is None:
            fid = insert_draft(con, d, release, created_by)
            idx[key] = fid
            linked[fid] = {s for s, _ in d.evidence}
            new.append(fid)
            continue
        fresh = [(s, sp) for s, sp in d.evidence if s not in linked[fid]]
        for s, sp in fresh:
            con.execute("INSERT INTO fact_evidence(fact_id, source_id, span) VALUES (?,?,?)",
                        (fid, s, sp))  # fmt: skip
            linked[fid].add(s)
        if fresh and fid not in extended and fid not in new:
            extended.append(fid)
    return {"drafts": len(drafts), "extended": extended, "new": new}


def retire(
    con: sqlite3.Connection, release: str, candidates: list[int]
) -> dict[str, Any]:  # fmt: skip
    """After canon: a candidate whose fact (or the fact that absorbed it) now has evidence at the
    release was rescued. The rest end at the previous release. Rows and evidence are kept."""
    last = asof.previous(release)
    ok = asof.alive(con, release)
    merged = _merge_map(con)
    supported: dict[int, bool] = {}

    def has_support(fid: int) -> bool:
        if fid not in supported:
            supported[fid] = any(s in ok for (s,) in con.execute(
                "SELECT source_id FROM fact_evidence WHERE fact_id = ?", (fid,)))  # fmt: skip
        return supported[fid]

    rescued = 0
    retired: list[int] = []
    for c in candidates:
        fin = final_id(con, merged, c)
        if not con.execute("SELECT 1 FROM fact WHERE id = ?", (fin,)).fetchone():
            continue
        if has_support(fin):
            rescued += 1
        elif fin not in retired:
            retired.append(fin)
    for fid in retired:
        con.execute("UPDATE fact SET valid_to = ?, status = 'retired' WHERE id = ?", (last, fid))
    return {"candidates": len(candidates), "rescued": rescued, "retired": retired}
