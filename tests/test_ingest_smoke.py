from __future__ import annotations

import sqlite3

import pytest

from brain import cli

# Needs the cached raw issues file and network/clone for docs and code; skipped on a bare checkout.
pytestmark = pytest.mark.skipif(
    not (cli.db.ROOT / "data" / "raw" / "issues_R1.jsonl").exists(),
    reason="run `brain build --release R1 --stage all` once to populate data/raw",
)


def counts(con: sqlite3.Connection) -> dict[str, int]:
    rows = con.execute("SELECT kind, count(*) FROM text_fts GROUP BY kind").fetchall()
    return dict(rows)


def test_build_and_rerun_idempotent(tmp_path):
    p = tmp_path / "t.db"
    cli.build("R1", "all", str(p))
    con = sqlite3.connect(p)
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
    assert {"node", "fact", "fact_evidence", "probe", "conflict", "text_fts", "image"} <= tables
    first = counts(con)
    for kind in ("doc", "code", "test", "issue", "pr"):
        assert first.get(kind, 0) > 0, kind
    hits = {
        r[0]
        for r in con.execute("SELECT kind FROM text_fts WHERE text_fts MATCH 'share' LIMIT 200")
    }
    assert {"doc", "code"} <= hits
    nodes = con.execute("SELECT count(*) FROM node").fetchone()[0]
    con.close()

    cli.build("R1", "all", str(p))
    con = sqlite3.connect(p)
    assert counts(con) == first
    assert con.execute("SELECT count(*) FROM node").fetchone()[0] == nodes
    assert con.execute("SELECT count(*) FROM node WHERE type='Release'").fetchone()[0] == 2
