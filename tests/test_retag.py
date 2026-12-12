from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from brain import db, migrate_retag
from brain.live.records import make_obs, obs_id
from brain.ontology import RANK_DOES, source_type


def _old_obs(con: sqlite3.Connection, sid: str) -> None:
    db.add_source(con, source_id=sid, release="R1", kind="live_observation", path="GET /a",
                  title="t", text="GET /a as guest (pub) -> 200",
                  attrs={"mode": "pub", "actor": "guest", "status": 200})  # fmt: skip


def _fixture(tmp_path: Path) -> sqlite3.Connection:
    con = db.connect(tmp_path / "t.db")
    _old_obs(con, "live:R1:pub:guest:get_memo")
    _old_obs(con, "live:R1:pub:guest:rss_explore")
    db.add_source(con, source_id="ui:R1:pub:guest:rss_explore", release="R1", kind="screenshot",
                  path="x.jpg", title="shot", text="dom")  # fmt: skip
    con.execute("UPDATE text_fts SET kind = 'ui' WHERE source_id = 'ui:R1:pub:guest:rss_explore'")
    con.execute(
        "INSERT INTO fact(id, subj, pred, obj, confidence, valid_from, status, created_by) "
        "VALUES (1, 'public memo', 'visible_to', 'guest: yes', 0.95, 'R1', 'current', 'live')"
    )
    con.execute("INSERT INTO fact_evidence VALUES (1, 'live:R1:pub:guest:get_memo', 'q')")
    con.execute("INSERT INTO fact_evidence VALUES (1, 'live:R1:pub:guest:rss_explore', 'q')")
    con.execute(
        "INSERT INTO probe(question_sig, release, sources_checked, result, at) "
        "VALUES ('live:x (pub)', 'R1', ?, 'found', 'now')",
        (json.dumps(["live:R1:pub:guest:get_memo"]),),
    )
    con.execute(
        "INSERT INTO conflict(fact_a, fact_b, rule_applied, winner, note) "
        "VALUES (1, 1, 'does: live > test > code > docs > issue', 1, ?)",
        ("saw live:R1:pub:guest:get_memo and live:R1:pub:guest:get_memo_x",),
    )
    con.commit()
    return con


def test_retag_renames_everywhere_and_is_idempotent(tmp_path: Path) -> None:
    con = _fixture(tmp_path)
    s1 = migrate_retag.retag(con, "R1", rewrite_raw=False)
    assert s1["nodes_renamed"] == 2 and s1["facts_retagged"] == 1
    # the screenshot keeps its id, the http observation gets a suffix
    assert s1["collisions_suffixed"] == ["ui:R1:pub:guest:rss_explore~http"]
    integ = migrate_retag.integrity(con)
    assert all(v == 0 for v in integ.values()), integ
    assert con.execute("SELECT created_by FROM fact").fetchone()[0] == "ingest"
    assert json.loads(con.execute("SELECT sources_checked FROM probe").fetchone()[0]) == [
        "ui:R1:pub:guest:get_memo"
    ]
    note, rule = con.execute("SELECT note, rule_applied FROM conflict").fetchone()
    # an unrelated id that only shares a prefix is not rewritten as a partial match
    assert note == "saw ui:R1:pub:guest:get_memo and live:R1:pub:guest:get_memo_x"
    assert "ui >" in rule
    s2 = migrate_retag.retag(con, "R1", rewrite_raw=False)
    assert s2["nodes_renamed"] == 0 and s2["facts_retagged"] == 0


def test_obs_id_matches_retag_convention() -> None:
    assert obs_id("R2", "priv", "bob", "x") == "ui:R2:priv:bob:x"
    assert obs_id("R1", "pub", "guest", "rss_explore") == "ui:R1:pub:guest:rss_explore~http"
    assert make_obs(release="R2", mode="pub", actor="dave", label="y", request="GET /",
                    status=200, body="")["id"] == "ui:R2:pub:dave:y"  # fmt: skip


def test_ui_ranks_between_live_and_test() -> None:
    assert source_type("ui:R1:pub:guest:x") == "ui"
    assert RANK_DOES.index("live") < RANK_DOES.index("ui") < RANK_DOES.index("test")
