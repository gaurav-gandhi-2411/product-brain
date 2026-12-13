from __future__ import annotations

from pathlib import Path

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
