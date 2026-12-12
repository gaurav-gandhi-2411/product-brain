from __future__ import annotations

import sqlite3
from pathlib import Path

from brain import asof, db, facts


def src(con: sqlite3.Connection, sid: str, rel: str, kind: str, path: str, text: str) -> None:
    db.add_source(con, source_id=sid, release=rel, kind=kind, path=path, title=sid, text=text)


def fact(con: sqlite3.Connection, fid: int, vf: str, vt: str | None, ev: list[str]) -> None:
    con.execute(
        "INSERT INTO fact(id, subj, pred, obj, confidence, valid_from, valid_to, status, "
        "created_by) VALUES (?, 'public memo', 'visible_to', ?, 0.5, ?, ?, 'current', 'ingest')",
        (fid, f"guest: {fid}", vf, vt),
    )
    for s in ev:
        con.execute("INSERT INTO fact_evidence VALUES (?, ?, 'span')", (fid, s))


def make(tmp_path: Path) -> sqlite3.Connection:
    con = db.connect(tmp_path / "t.db")
    src(con, "doc:R1:a#x", "R1", "doc", "a", "one")
    src(con, "doc:R2:a#x", "R2", "doc", "a", "one")
    src(con, "issue:#5", "R1", "issue", "#5", "old issue")  # outside the R2 window
    src(con, "issue:#7", "R1", "issue", "#7", "seen again")
    src(con, "issue:R2:#7", "R2", "issue", "#7", "seen again, closed")
    fact(con, 1, "R1", None, ["doc:R1:a#x", "doc:R2:a#x"])
    fact(con, 2, "R1", "R1", ["doc:R1:a#x"])
    fact(con, 3, "R2", None, ["doc:R2:a#x"])
    fact(con, 4, "R1", None, ["issue:#5"])
    fact(con, 5, "R1", None, ["issue:#7"])
    con.commit()
    return con


def test_valid_to_is_the_last_release_it_holds(tmp_path: Path) -> None:
    con = make(tmp_path)
    at = {r: {f[0] for f in asof.valid_facts(con, r)} for r in ("R1", "R2")}
    assert at["R1"] == {1, 2, 4, 5}
    assert at["R2"] == {1, 3, 4, 5}
    assert {f["id"] for f in facts.query(con, "R2", "public memo")} == at["R2"]


def test_issues_outside_the_window_stay_alive_but_refetched_ones_do_not(tmp_path: Path) -> None:
    con = make(tmp_path)
    ok = asof.alive(con, "R2")
    assert "issue:#5" in ok and "issue:#7" not in ok and "issue:R2:#7" in ok
    assert "doc:R1:a#x" not in ok and "doc:R2:a#x" in ok
    assert "doc:R2:a#x" not in asof.alive(con, "R1")


def test_types_and_confidence_use_only_evidence_at_the_release(tmp_path: Path) -> None:
    con = make(tmp_path)
    assert asof.types_at(con, "R1")[1] == {"docs"}  # the R2 row does not count at R1
    assert asof.type_counts(con, "R2")["facts"] == 4
    # docs facts 1 and 3 move to 0.7, issue fact 4 stays 0.5, fact 5 has no evidence at R2
    assert asof.recompute_confidence(con, "R2") == 2
    got = dict(con.execute("SELECT id, confidence FROM fact WHERE id IN (1, 3, 4)"))
    assert got == {1: 0.7, 3: 0.7, 4: 0.5}
