from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from brain import canon, db


def add(con: sqlite3.Connection, fid: int, obj: str, sources: list[str], status: str = "current",
        pred: str = "share_link_exposes", subj: str = "share link") -> None:  # fmt: skip
    con.execute(
        "INSERT INTO fact(id, subj, pred, obj, confidence, valid_from, status, created_by) "
        "VALUES (?,?,?,?,0.5,'R1',?,'ingest')", (fid, subj, pred, obj, status),
    )  # fmt: skip
    for s in sources:
        con.execute("INSERT INTO fact_evidence VALUES (?,?,?)", (fid, s, f"span {fid} {s}"))


class FakeRunner:
    """Answers the first group with whatever classes it was built with, and counts calls."""

    def __init__(self, classes: list[dict[str, Any]]) -> None:
        self.classes = classes
        self.calls = 0

    def __call__(self, reqs: list[dict[str, Any]]) -> list[str]:
        self.calls += len(reqs)
        return [json.dumps([{"group": 0, "classes": self.classes}]) for _ in reqs]


def make(tmp_path: Path) -> sqlite3.Connection:
    con = db.connect(tmp_path / "t.db")
    add(con, 1, "the memo itself", ["doc:R1:a#x"])
    add(con, 2, "the memo content", ["code:R1:c1"], status="conflicted")
    add(con, 3, "the memo body", ["ui:R1:pub:guest:g"])
    add(con, 4, "attachments", ["doc:R1:a#y"])
    con.commit()
    return con


def test_merge_unions_evidence_and_recomputes_confidence(tmp_path: Path) -> None:
    con = make(tmp_path)
    fake = FakeRunner([{"ids": [1, 2, 3], "canonical_object": "the memo"},
                       {"ids": [4], "canonical_object": "attachments"}])  # fmt: skip
    out = canon.run(con, "R1", runner=fake)
    rows = con.execute("SELECT id, obj, confidence, status FROM fact ORDER BY id").fetchall()
    # ui 0.95 plus two agreeing types is 1.05, capped; one member was conflicted
    assert rows[0] == (1, "memo", 0.99, "conflicted")
    n = con.execute("SELECT COUNT(*) FROM fact_evidence WHERE fact_id = 1").fetchone()[0]
    assert n == 3
    merged = con.execute("SELECT old_id, new_id FROM fact_merge ORDER BY old_id").fetchall()
    assert merged == [(2, 1), (3, 1)]
    assert out["after"]["types_ge3"] == 1 and out["before"]["types_ge3"] == 0


def test_exact_duplicates_merge_without_the_model(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "t.db")
    add(con, 1, "The Memo.", ["doc:R1:a#x"])
    add(con, 2, "memo", ["code:R1:c1"])
    con.commit()
    fake = FakeRunner([])
    out = canon.run(con, "R1", runner=fake)
    assert out["deterministic"]["exact_merged"] == 1 and fake.calls == 0
    assert con.execute("SELECT COUNT(*), MAX(confidence) FROM fact").fetchone() == (1, 0.9)


def test_opposite_polarity_and_numbers_are_never_merged(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "t.db")
    add(con, 1, "guest: yes", ["doc:R1:a#x"], pred="visible_to", subj="public memo")
    add(con, 2, "guest: no", ["ui:R1:pub:guest:g"], pred="visible_to", subj="public memo")
    con.commit()
    fake = FakeRunner([{"ids": [1, 2], "canonical_object": "guest: yes"}])
    out = canon.run(con, "R1", runner=fake)
    assert out["classes_merged"] == 0
    assert out["guard_rejections"] == {"polarity_or_number_mismatch": 1}
    assert con.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 2
    ok, _ = canon.check_class("expires_after", [(1, "200 ok"), (2, "401 ok")], "ok")
    assert ok is None


def test_every_id_exactly_once_or_group_is_rejected() -> None:
    facts = {1: "a", 2: "b", 3: "c"}
    cls = [{"ids": [1, 2], "canonical_object": "ab"}]  # id 3 is missing
    ok, rej = canon.apply_guards("share_link_exposes", facts, cls)
    assert ok == [] and rej == {"id_coverage": 1}
    dup = [{"ids": [1, 2], "canonical_object": "x"}, {"ids": [2, 3], "canonical_object": "y"}]
    assert canon.apply_guards("share_link_exposes", facts, dup)[1] == {"id_coverage": 1}
    assert canon.apply_guards("share_link_exposes", facts, "nope")[1] == {"bad_shape": 1}


def test_rerun_asks_nothing_and_changes_nothing(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "t.db")
    add(con, 1, "memo body", ["doc:R1:a#x"])
    add(con, 2, "the content of the memo", ["code:R1:c1"])
    add(con, 3, "other thing", ["code:R1:c2"])
    con.commit()
    fake = FakeRunner([{"ids": [1, 2], "canonical_object": "memo content"},
                       {"ids": [3], "canonical_object": "other thing"}])  # fmt: skip
    a = canon.run(con, "R1", runner=fake)
    snap = con.execute("SELECT id, obj, confidence FROM fact ORDER BY id").fetchall()
    b = canon.run(con, "R1", runner=fake)
    assert fake.calls == 1 and b["batches"] == 0 and b["groups_skipped_done"] == 1
    assert con.execute("SELECT id, obj, confidence FROM fact ORDER BY id").fetchall() == snap
    assert a["classes_merged"] == 1 and b["classes_merged"] == 0
    assert snap == [(1, "memo content", 0.9), (3, "other thing", 0.5)]


def test_scope_spans_releases_and_skips_retired_and_other_groups(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "t.db")
    add(con, 1, "memo body", ["doc:R1:a#x"])
    add(con, 2, "memo bodies", ["doc:R1:a#y"])
    con.execute("UPDATE fact SET valid_to = 'R1', status = 'retired' WHERE id = 2")
    add(con, 3, "other thing", ["doc:R1:a#z"], subj="other")
    add(con, 4, "the memo content", ["doc:R2:a#x"])
    add(con, 5, "other stuff", ["doc:R2:a#w"], subj="other")
    con.execute("UPDATE fact SET valid_from = 'R2' WHERE id IN (4, 5)")
    con.commit()
    fake = FakeRunner([{"ids": [1, 4], "canonical_object": "memo content"}])
    scope = (True, {("share link", "share_link_exposes")})
    out = canon.run(con, "R2", runner=fake, scope=scope)
    assert out["classes_merged"] == 1 and fake.calls == 1
    rows = con.execute("SELECT id, obj, valid_from FROM fact ORDER BY id").fetchall()
    # the R1 fact survives with the R2 phrase merged in, the retired one is untouched
    assert rows == [(1, "memo content", "R1"), (2, "memo bodies", "R1"),
                    (3, "other thing", "R1"), (5, "other stuff", "R2")]  # fmt: skip


def test_update_merge_keeps_earlier_release_conflict_rows(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "t.db")
    add(con, 1, "memo body", ["doc:R1:a#x"])
    add(con, 2, "the memo content", ["doc:R2:a#x"])
    add(con, 3, "other", ["doc:R1:a#y"], subj="x")
    con.execute("UPDATE fact SET valid_from = 'R2' WHERE id = 2")
    for a, b, rel in ((2, 3, "R1"), (1, 3, "R2")):
        con.execute("INSERT INTO conflict(fact_a, fact_b, rule_applied, release) VALUES (?,?,'r',?)",
                    (a, b, rel))  # fmt: skip
    canon.merge_facts(con, [1, 2], "memo", "{}", update_release="R2")
    rows = con.execute("SELECT fact_a, fact_b, release FROM conflict").fetchall()
    assert rows == [(1, 3, "R1")]  # R1 row follows the survivor, the R2 row is rebuilt later


def test_keyed_keys_must_overlap() -> None:
    mem = [(1, "guest: yes"), (2, "admin: yes")]
    assert canon.check_class("visible_to", mem, "guest: yes")[1] == "keyed_key_mismatch"
    same = [(1, "list shares of a private memo: no"), (2, "list share links of private memo: no")]
    assert canon.check_class("role_can", same, "list shares of a private memo: no")[1] is None
