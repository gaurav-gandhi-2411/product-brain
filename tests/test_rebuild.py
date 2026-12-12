from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest
from test_update import CanonFake, llm_fake, make

from brain import db, rebuild, update


def test_clear_derived_empties_the_fact_tables(tmp_path: Path) -> None:
    con, _ = make(tmp_path)
    out = rebuild.clear_derived(con)
    assert out["fact"] == 6 and out["fact_evidence"] == 6
    assert con.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM node").fetchone()[0] > 0  # sources stay


def test_open_copy_refuses_the_real_db() -> None:
    with pytest.raises(SystemExit):
        rebuild.open_copy(db.DEFAULT_DB)


def test_full_rebuild_and_agreement_with_the_incremental_db(tmp_path: Path) -> None:
    inc, _ = make(tmp_path)
    update.run(inc, runner=llm_fake, canon_runner=CanonFake(), out_dir=None)
    inc.commit()
    copy = tmp_path / "full.db"
    shutil.copy(tmp_path / "u.db", copy)
    full = rebuild.open_copy(copy)
    rebuild.clear_derived(full)
    s = rebuild.full_rebuild(full, "R2", runner=llm_fake, canon_runner=CanonFake())
    # R2 only: the section that vanished and the R1 issue are not there to state anything
    assert s["counts"]["facts_valid"] == 4
    assert set(s["phases"]) == {"extract", "ui_facts", "canon", "conflicts"}
    a = rebuild.agreement(inc, full, "R2")
    assert a["strict_common"] == 3  # the paraphrase is its own fact in the full db
    assert a["lenient_recall_of_full"] == 1.0  # canon in the updated db folded it in
    # the incremental db also keeps the R1 facts that live on through unchanged sources
    assert a["incremental_facts"] == 6 and a["incremental_only"] == 2
    assert {x["side"] for x in a["samples"]} == {"incremental only"}
    assert all(x["cause"] for x in a["samples"])
    assert isinstance(full, sqlite3.Connection)
