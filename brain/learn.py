from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from brain import asof, db, retrieve
from brain.live.records import now_iso
from brain.redact import mask


class CorrectionError(ValueError):
    """The correction cannot be written as asked; the message says what to do instead."""


def learn_live(
    db_path: str | Path, invs: list[Any], goal: str
) -> dict[str, int]:  # fmt: skip
    """Keep what `ask` saw in a live run: the observations become live_observation sources and
    the findings and responses become created_by='live' facts. Seen at both releases, a fact
    runs from R1 (as triage does); seen at one release only, it is stored for that release, and
    an R1-only fact is stored as R1..R1, the shape check_staleness needs for R1-only evidence.
    A fact that is already there is not written twice."""
    from brain import triage2
    from brain.live.investigator import Investigation, persist

    merged: dict[str, Investigation] = {}
    for inv in invs:
        if not inv.observations:
            continue
        m = merged.setdefault(inv.release, Investigation(goal, inv.role, inv.release, inv.mode,
                                                         inv.run_id))  # fmt: skip
        m.observations += inv.observations
        m.findings += inv.findings
    if not merged:
        return {"sources": 0, "facts": 0}
    con = db.connect(db_path)
    try:
        n_src = sum(len(persist(con, i.run_id, i)) for i in invs if i.observations)
        if len(merged) == len(triage2.RELEASES):
            facts = triage2.derive_live(merged, goal)
        else:
            (rel, inv), = merged.items()
            facts = [triage2.LiveFact(s, p, v["obj"], rel, "R1" if rel == "R1" else None, v["ev"])
                     for (s, p, _), v in triage2._release_facts(inv, goal).items()]  # fmt: skip
        n_fact = 0
        for f in facts:
            if con.execute("SELECT 1 FROM fact WHERE subj = ? AND pred = ? AND obj = ? AND "
                           "valid_from = ? AND created_by = ?",
                           (f.subj, f.pred, f.obj, f.valid_from, triage2.LIVE_BY)).fetchone():
                continue  # fmt: skip
            cur = con.execute(
                "INSERT INTO fact(subj, pred, obj, confidence, valid_from, valid_to, status, "
                "created_by) VALUES (?,?,?,?,?,?,?,?)",
                (f.subj, f.pred, f.obj, triage2.inv_mod.CONFIDENCE, f.valid_from, f.valid_to,
                 "retired" if f.valid_to else "current", triage2.LIVE_BY))  # fmt: skip
            con.executemany("INSERT INTO fact_evidence(fact_id, source_id, span) VALUES (?,?,?)",
                            [(int(cur.lastrowid or 0), s, sp) for s, sp in f.evidence])  # fmt: skip
            n_fact += 1
        con.commit()
    finally:
        con.close()
    retrieve.ensure_fact_fts(db_path)
    return {"sources": n_src, "facts": n_fact}


def find_target(con: sqlite3.Connection, db_path: str | Path, target: str, release: str) -> int:
    """`fact:<id>` names a fact. Anything else is searched like a question and the best fact that
    holds at the release wins."""
    m = re.fullmatch(r"fact:(\d+)", target.strip())
    if m:
        if con.execute("SELECT 1 FROM fact WHERE id = ?", (int(m.group(1)),)).fetchone():
            return int(m.group(1))
        raise CorrectionError(f"no fact with id {m.group(1)}")
    retrieve.ensure_fact_fts(db_path)
    rt = retrieve.Retriever(db_path, memory=False)
    try:
        hits = [h for h in rt.graph(target, [release], limit=5) if h.kind == "fact"]
    finally:
        rt.close()
    if not hits:
        raise CorrectionError(f"no fact at {release} matches {target!r}; pass fact:<id>")
    return int(hits[0].meta["fact_id"])


def correct(
    db_path: str | Path, target: str, correction: str, release: str = "R2", obj: str | None = None,
) -> dict[str, Any]:  # fmt: skip
    """Write a Correction node and a created_by='correction' fact that replaces the target at
    `release`. The target is retired as 'valid R1..R1', the shape check_staleness requires, so
    the correction can only start at the second release. Returns what was written."""
    order = asof.order()
    prev = asof.previous(release)
    if prev is None or prev != order[0]:
        raise CorrectionError(
            f"a correction starts at {order[1]}: it retires the fact at {order[0]}"
        )
    con = db.connect(db_path)
    try:
        fid = find_target(con, db_path, target, release)
        subj, pred, old_obj, vf, vt, _, by = con.execute(
            "SELECT subj, pred, obj, valid_from, valid_to, status, created_by FROM fact WHERE id = ?",
            (fid,)).fetchone()  # fmt: skip
        if vf != prev or by == "correction" or (vt is not None and vt != release):
            raise CorrectionError(
                f"fact {fid} runs {vf}..{vt or 'now'} ({by}); a correction needs a fact that "
                f"starts at {prev} and is still open or ends at {release}")  # fmt: skip
        h = hashlib.sha256(f"{fid}|{correction}".encode()).hexdigest()[:8]
        cid = f"correction:{release}:{h}"
        text = mask(correction)
        con.execute(
            "INSERT OR REPLACE INTO node(id, type, name, attrs) VALUES (?, 'Correction', ?, ?)",
            (f"corr:{h}", text[:80], json.dumps({"target_fact": fid, "release": release,
                                                  "text": text, "at": now_iso()})))  # fmt: skip
        db.add_source(con, source_id=cid, release=release, kind="correction",
                      path="brain correct", title=f"correction of fact {fid}", text=text)  # fmt: skip
        con.execute("UPDATE fact SET valid_to = ?, status = 'retired' WHERE id = ?", (prev, fid))
        new_obj = mask(obj) if obj else text
        cur = con.execute(
            "INSERT INTO fact(subj, pred, obj, confidence, valid_from, valid_to, status, "
            "created_by) VALUES (?,?,?,?,?,NULL,'current','correction')",
            (subj, pred, new_obj, 0.99, release))  # fmt: skip
        nid = int(cur.lastrowid or 0)
        con.execute("INSERT INTO fact_evidence(fact_id, source_id, span) VALUES (?,?,?)",
                    (nid, cid, text[:160]))  # fmt: skip
        con.commit()
    finally:
        con.close()
    return {"retired_fact": fid, "was": f"{subj} | {pred} | {old_obj}", "new_fact": nid,
            "now": f"{subj} | {pred} | {new_obj}", "correction_node": f"corr:{h}",
            "evidence": cid}  # fmt: skip
