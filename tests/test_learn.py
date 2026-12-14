from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fixture_db import build

from brain import asof, db, learn, retrieve


def test_correction_retires_the_target_and_adds_its_replacement(tmp_path: Path) -> None:
    p = build(tmp_path / "f.db")
    res = learn.correct(p, "fact:4", "admins cannot read private memos", "R2")
    assert res["retired_fact"] == 4 and res["now"].endswith("admins cannot read private memos")
    con = db.connect(p)
    assert con.execute("SELECT valid_to, status FROM fact WHERE id = 4").fetchone() == (
        "R1",
        "retired",
    )
    new = con.execute("SELECT valid_from, valid_to, created_by FROM fact WHERE id = ?",
                      (res["new_fact"],)).fetchone()  # fmt: skip
    assert new == ("R2", None, "correction")
    ev = con.execute("SELECT source_id FROM fact_evidence WHERE fact_id = ?",
                     (res["new_fact"],)).fetchone()[0]  # fmt: skip
    assert ev in asof.alive(con, "R2")  # check_staleness will find support for it
    assert con.execute("SELECT type FROM node WHERE id = ?",
                       (res["correction_node"],)).fetchone() == ("Correction",)  # fmt: skip
    retrieve.ensure_fact_fts(p)
    rt = retrieve.Retriever(p, memory=True)
    r2 = {h.meta["fact_id"] for h in rt.graph("private memo admin", ["R2"]) if h.kind == "fact"}
    r1 = {h.meta["fact_id"] for h in rt.graph("private memo admin", ["R1"]) if h.kind == "fact"}
    assert res["new_fact"] in r2 and 4 not in r2 and 4 in r1
    rt.close()


def test_corrections_that_cannot_be_written_say_why(tmp_path: Path) -> None:
    p = build(tmp_path / "f.db")
    with pytest.raises(learn.CorrectionError, match="starts at R2"):
        learn.correct(p, "fact:4", "x", "R1")
    with pytest.raises(learn.CorrectionError, match="no fact with id"):
        learn.correct(p, "fact:999", "x", "R2")
    with pytest.raises(learn.CorrectionError, match="needs a fact that starts at R1"):
        learn.correct(p, "fact:2", "x", "R2")  # fact 2 starts at R2


def _investigation(release: str, run: str, status: int = 200) -> Any:
    from brain.live.investigator import Investigation

    obs = {"id": f"live:{release}:{run}:1", "release": release, "mode": "pub", "actor": "bob",
           "tool": "http", "status": status, "screenshot_id": None, "at": "2026-01-01T00:00:00",
           "request": {"method": "DELETE", "path": "/api/v1/comments/abc123", "json": None,
                       "query": None},
           "body_excerpt": "ok"}  # fmt: skip
    return Investigation("try delete", "bob", release, "pub", run, observations=[obs],
                         findings=["bob deleted his comment (200)"], stop="done")  # fmt: skip


def test_learn_live_stores_sources_and_live_facts_once(tmp_path: Path) -> None:
    p = build(tmp_path / "l.db")
    n = learn.learn_live(p, [_investigation("R2", "aaa111"), _investigation("R2", "bbb222")],
                         "can bob delete his comment")  # fmt: skip
    assert n["sources"] == 2 and n["facts"] >= 2
    con = db.connect(p)
    sid = "live:R2:aaa111:1"
    assert con.execute("SELECT json_extract(attrs, '$.kind') FROM node WHERE id = ?",
                       (sid,)).fetchone() == ("live_observation",)  # fmt: skip
    rows = con.execute("SELECT valid_from, valid_to, status FROM fact WHERE created_by = 'live' "
                       "AND subj LIKE 'DELETE%'").fetchall()  # fmt: skip
    assert rows == [("R2", None, "current")]  # two runs, one identical fact
    ev = con.execute("SELECT source_id FROM fact_evidence WHERE fact_id = (SELECT id FROM fact "
                     "WHERE subj LIKE 'DELETE%')").fetchall()  # fmt: skip
    assert ev and all(e[0].startswith("live:R2:") for e in ev)
    con.close()
    again = learn.learn_live(p, [_investigation("R2", "aaa111")], "can bob delete his comment")
    assert again["facts"] == 0  # idempotent
    rt = retrieve.Retriever(p, memory=True)
    assert any(h.meta.get("created_by") == "live" and "DELETE" in h.text
               for h in rt.graph("delete comment bob", ["R2"]) if h.kind == "fact")  # fmt: skip
    rt.close()
    nm = retrieve.Retriever(p, memory=False)  # --no-memory ignores what was learned
    assert not any("DELETE" in h.text for h in nm.graph("delete comment bob", ["R2"])
                   if h.kind == "fact")  # fmt: skip
    nm.close()


def test_learn_live_r1_only_fact_is_retired_at_r1_and_nothing_is_a_noop(tmp_path: Path) -> None:
    p = build(tmp_path / "l.db")
    assert learn.learn_live(p, [], "x") == {"sources": 0, "facts": 0}
    learn.learn_live(p, [_investigation("R1", "ccc333")], "can bob delete his comment")
    con = db.connect(p)
    assert con.execute("SELECT valid_from, valid_to, status FROM fact WHERE subj LIKE 'DELETE%'"
                       ).fetchone() == ("R1", "R1", "retired")  # fmt: skip
    from brain import update

    assert update.check_staleness(con)["retired_malformed"] == []
    con.close()
