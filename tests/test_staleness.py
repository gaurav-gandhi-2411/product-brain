from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_update import CanonFake, llm_fake, make

from brain import asof, db, facts, retrieve, update

REAL = db.DEFAULT_DB
OK = {"current_without_support": [], "as_of_mismatch": [], "retired_malformed": []}


def as_of_checks(path: Path) -> int:
    """Query the db as of each release through both routes. Returns how many hits it looked at."""
    retrieve.ensure_fact_fts(path)
    con = db.connect(path)
    rt = retrieve.Retriever(path)
    rows = con.execute("SELECT id, subj, pred, obj, valid_from, valid_to FROM fact").fetchall()
    seen = 0
    retired = [r for r in rows if r[5] is not None]
    for rel in asof.order():
        for fid, subj, pred, obj, vf, vt in rows[:60] + retired:
            hits = [h for h in rt.graph(f"{subj} {pred} {obj}", [rel]) if h.kind == "fact"]
            for h in hits:
                seen += 1
                m = h.meta
                assert retrieve.release_ok(m["valid_from"], m["valid_to"], rel)
                # never a fact from a later release, never one that ended before this release
                assert asof.order().index(m["valid_from"]) <= asof.order().index(rel)
                assert m["valid_to"] is None or asof.order().index(m["valid_to"]) >= (
                    asof.order().index(rel))  # fmt: skip
        for f in facts.query(con, rel, ""):
            seen += 1
            row = con.execute("SELECT valid_from, valid_to FROM fact WHERE id = ?",
                              (f["id"],)).fetchone()  # fmt: skip
            assert retrieve.release_ok(row[0], row[1], rel)
    first = asof.order()[0]
    for fid, subj, pred, obj, vf, vt in retired:
        assert vt == first
        # a fact retired at R1 is still a valid answer as of R1
        assert fid in {f["id"] for f in facts.query(con, first, subj)}
        later = asof.order()[asof.order().index(first) + 1]
        assert fid not in {f["id"] for f in facts.query(con, later, subj)}
    rt.close()
    con.close()
    return seen


def test_staleness_on_a_fixture_update(tmp_path: Path) -> None:
    con, ids = make(tmp_path)
    update.run(con, runner=llm_fake, canon_runner=CanonFake(), out_dir=None)
    con.close()
    assert update.check_staleness(db.connect(tmp_path / "u.db")) == OK
    assert as_of_checks(tmp_path / "u.db") > 0
    con = db.connect(tmp_path / "u.db")
    # R1 answers keep the fact that ended, R2 answers do not
    r1 = {f["id"] for f in facts.query(con, "R1", "")}
    r2 = {f["id"] for f in facts.query(con, "R2", "")}
    assert ids["flip"] in r1 and ids["flip"] not in r2
    assert not any(f["id"] > max(ids.values()) for f in facts.query(con, "R1", ""))


def test_a_current_fact_resting_on_dead_sources_is_reported(tmp_path: Path) -> None:
    con, ids = make(tmp_path)
    update.run(con, runner=llm_fake, canon_runner=CanonFake(), out_dir=None)
    con.execute("UPDATE fact SET valid_to = NULL, status = 'current' WHERE id = ?", (ids["gone"],))
    con.execute("UPDATE fact SET valid_to = 'R2' WHERE id = ?", (ids["flip"],))
    bad = update.check_staleness(con)
    assert bad["current_without_support"] == [ids["gone"]]
    assert bad["retired_malformed"] == [ids["flip"]]


@pytest.mark.skipif(not REAL.exists(), reason="no brain.db")
def test_staleness_on_the_real_db(tmp_path: Path) -> None:
    copy = tmp_path / "real.db"  # ensure_fact_fts writes, so never the original
    shutil.copy(REAL, copy)
    assert update.check_staleness(db.connect(copy)) == OK
    assert as_of_checks(copy) > 0
