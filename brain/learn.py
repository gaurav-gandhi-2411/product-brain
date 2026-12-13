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
