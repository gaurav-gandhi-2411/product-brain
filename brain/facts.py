from __future__ import annotations

import sqlite3
from typing import Any

from brain import db
from brain.asof import valid_sql
from brain.ontology import norm_entity
from brain.redact import mask


def query(con: sqlite3.Connection, release: str, subj: str) -> list[dict[str, Any]]:
    """Facts whose subject contains the (normalised) text, with evidence ids and spans."""
    s = norm_entity(subj)
    cond, params = valid_sql(release)  # as of the release: R1 facts that live on count at R2
    rows = con.execute(
        "SELECT id, subj, pred, obj, confidence, status, created_by FROM fact "
        f"WHERE {cond} AND instr(subj, ?) > 0 ORDER BY confidence DESC, id", (*params, s),
    ).fetchall()  # fmt: skip
    out = []
    for fid, sub, pred, obj, conf, status, by in rows:
        ev = con.execute(
            "SELECT source_id, span FROM fact_evidence WHERE fact_id = ?", (fid,)
        ).fetchall()  # fmt: skip
        out.append({"id": fid, "subj": sub, "pred": pred, "obj": obj, "confidence": conf,
                    "status": status, "created_by": by,
                    "evidence": [{"source_id": a, "span": mask(b or "")} for a, b in ev]})  # fmt: skip
    return out


def show(release: str, subj: str, db_path: str | None = None) -> None:
    con = db.connect(db_path)
    for f in query(con, release, subj):
        print(f"#{f['id']} {f['subj']} | {f['pred']} | {mask(f['obj'])}  "
              f"conf={f['confidence']} {f['status']} by={f['created_by']}")  # fmt: skip
        for e in f["evidence"]:
            print(f'    {e["source_id"]}  "{e["span"][:100]}"')
    con.close()
