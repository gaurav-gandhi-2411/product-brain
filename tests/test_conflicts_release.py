from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from brain import conflicts, db

REAL = db.DEFAULT_DB


def node(con: sqlite3.Connection, sid: str, rel: str) -> None:
    db.add_source(con, source_id=sid, release=rel, kind=sid.split(":")[0], path=sid, title=sid,
                  text=sid + " " + rel)  # fmt: skip


def fact(con: sqlite3.Connection, fid: int, obj: str, vf: str, vt: str | None, ev: list[str],
         status: str = "current") -> None:  # fmt: skip
    con.execute(
        "INSERT INTO fact(id, subj, pred, obj, confidence, valid_from, valid_to, status, "
        "created_by) VALUES (?, 'private memo', 'visible_to', ?, 0.7, ?, ?, ?, 'ingest')",
        (fid, obj, vf, vt, status),
    )
    for s in ev:
        con.execute("INSERT INTO fact_evidence VALUES (?, ?, 'q')", (fid, s))


def make(tmp_path: Path) -> sqlite3.Connection:
    con = db.connect(tmp_path / "t.db")
    for sid, rel in [("doc:R1:a#x", "R1"), ("ui:R1:pub:admin:m", "R1"), ("doc:R2:a#x", "R2"),
                     ("ui:R2:pub:admin:m", "R2")]:  # fmt: skip
        node(con, sid, rel)
    # R1: docs say no, the app said no too (same types, no conflict). R2: docs still say no,
    # the app now says yes.
    fact(con, 1, "admin: no", "R1", None, ["doc:R1:a#x", "doc:R2:a#x"])
    fact(con, 2, "admin: no", "R1", "R1", ["ui:R1:pub:admin:m"], status="retired")
    fact(con, 3, "admin: yes", "R2", None, ["ui:R2:pub:admin:m"])
    con.commit()
    return con


def test_a_change_between_releases_is_not_a_conflict(tmp_path: Path) -> None:
    con = make(tmp_path)
    r1 = conflicts.run(con, "R1")
    assert r1["conflict_rows"] == 0  # fact 3 does not exist at R1
    r2 = conflicts.run(con, "R2")
    assert r2["conflict_rows"] == 1 and r2["detect"]["with_winner"] == 1
    # fact 2 is retired at R1 and never meets fact 3, fact 1 (docs only) is the one in conflict
    rows = con.execute("SELECT fact_a, fact_b, winner, release FROM conflict").fetchall()
    assert rows == [(1, 3, 3, "R2")]
    st = dict(con.execute("SELECT id, status FROM fact"))
    assert st == {1: "conflicted", 2: "retired", 3: "current"}


def test_doc_vs_app_is_found_without_ids(tmp_path: Path) -> None:
    con = make(tmp_path)
    conflicts.run(con, "R2")
    found = conflicts.doc_vs_app(con, "R2")
    assert len(found) == 1
    sides = {tuple(s["types"]): s["triple"] for s in found[0]["sides"]}
    assert sides == {("docs",): ["private memo", "visible_to", "admin: no"],
                     ("ui",): ["private memo", "visible_to", "admin: yes"]}  # fmt: skip
    # a rerun drops and rebuilds only this release's rows
    assert conflicts.run(con, "R2")["conflict_rows"] == 1


def test_bridge_joins_two_phrasings_of_one_claim(tmp_path: Path) -> None:
    con = make(tmp_path)
    node(con, "doc:R2:b#y", "R2")
    con.execute(
        "INSERT INTO fact(id, subj, pred, obj, confidence, valid_from, status, created_by) "
        "VALUES (9, 'admin', 'role_can', 'read private memos: no', 0.7, 'R2', 'current', 'ingest')"
    )
    con.execute("INSERT INTO fact_evidence VALUES (9, 'doc:R2:b#y', 'admins cannot read')")
    con.commit()
    plain = conflicts.run(con, "R2")
    assert plain["conflict_rows"] == 1  # without the bridge only 1 against 3 is seen
    bridged = conflicts.run(con, "R2", bridge=True)
    pairs = {(a, b) for a, b in con.execute("SELECT fact_a, fact_b FROM conflict")}
    assert bridged["conflict_rows"] == 2 and (3, 9) in pairs
    # R1 is not retro-fitted, its rows stay what they were
    assert conflicts.run(con, "R1")["conflict_rows"] == 0
    assert conflicts.bridge_key("visible_to", "private memo", "admin: no") == (
        ("admin", "read|private"), "no")  # fmt: skip
    assert conflicts.bridge_key("visible_to", "private memo in private mode", "admin: no") is None


@pytest.mark.skipif(not REAL.exists(), reason="no brain.db")
def test_r1_conflict_rows_survive_on_the_real_db(tmp_path: Path) -> None:
    q = "SELECT fact_a, fact_b, rule_applied, winner, note FROM conflict WHERE release = 'R1' "
    q += "ORDER BY fact_a, fact_b"
    copy = tmp_path / "copy.db"
    shutil.copy(REAL, copy)
    con = db.connect(copy)  # adds the release column to a db from before D8
    before = con.execute(q).fetchall()
    # rerunning R1 after an R2 update rebuilds its import facts, so check the stored rows: the
    # update must keep all six and both facts of each must still exist
    assert len(before) == 6
    ids = {r[0] for r in con.execute("SELECT id FROM fact")}
    for a, b in con.execute("SELECT fact_a, fact_b FROM conflict WHERE release = 'R1'"):
        assert a in ids and b in ids
