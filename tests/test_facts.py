from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from brain import conflicts, db, extract, livefacts
from brain.live.records import insert_observation, make_obs
from brain.ontology import confidence, norm_entity, norm_obj, source_type

TEXTS = {"doc:R1:a#x": "A public memo is visible to  everyone.\nPrivate memos are owner only."}


def item(**kw: str) -> dict[str, str]:
    base = {"subj": "public memo", "pred": "visible_to", "obj": "guest: yes",
            "source_id": "doc:R1:a#x", "span": "A public memo is visible to everyone."}  # fmt: skip
    return {**base, **kw}


def test_validator_accepts_whitespace_normalised_verbatim_span() -> None:
    ok, drops = extract.validate([item()], TEXTS)
    assert len(ok) == 1 and not drops


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        ({"span": "A public memo is visible to everybody."}, "span_not_verbatim"),
        ({"pred": "likes"}, "pred_not_in_vocabulary"),
        ({"source_id": "doc:R1:other#y"}, "source_not_in_batch"),
        ({"span": "x" * 201}, "span_too_long"),
        ({"obj": "guest"}, "bad_object_shape"),
        ({"obj": ""}, "missing_field"),
    ],
)
def test_validator_drops_and_counts(bad: dict[str, str], reason: str) -> None:
    ok, drops = extract.validate([item(**bad)], TEXTS)
    assert ok == [] and drops[reason] == 1


def test_validator_drops_non_objects() -> None:
    ok, drops = extract.validate(["nope", 3], TEXTS)
    assert ok == [] and drops["not_an_object"] == 2


def test_confidence_hand_computed() -> None:
    assert confidence(["docs"]) == 0.7
    assert confidence(["docs", "docs"]) == 0.7
    assert confidence(["code", "code"]) == 0.85
    assert confidence(["docs", "code"]) == 0.9  # 0.85 + 0.05
    assert confidence(["issue", "docs"]) == 0.75  # 0.70 + 0.05
    assert confidence(["live", "test", "code"]) == 0.99  # 0.95 + 0.10 = 1.05, capped
    assert confidence(["live", "test", "code", "docs", "issue"]) == 0.99


def test_source_type_prefixes() -> None:
    got = [source_type(s) for s in ("ui:R1:x", "pr:#1", "doc:R1:a", "live:R1:x", "test:R1:t")]
    assert got == ["ui", "issue", "docs", "live", "test"]


def test_normaliser_aliases() -> None:
    assert norm_entity("  The Anonymous User. ") == "guest"
    assert norm_entity("Share tokens") == "share link"
    assert norm_entity("PUBLIC") == "public"
    assert norm_entity("Public memos") == "public memo"
    assert norm_obj("visible_to", "Visitor: YES") == "guest: yes"


def test_dedupe_merges_sources() -> None:
    v = [
        item(),
        item(subj="Public Memos", obj="anonymous: yes", source_id="code:R1:c", span="s"),
        item(obj="guest: no"),
    ]
    out = extract.dedupe(v)
    assert len(out) == 2
    merged = next(d for d in out if d.obj == "guest: yes")
    assert len(merged.evidence) == 2


def test_make_batches_respects_limits() -> None:
    cs = [extract.Chunk(f"doc:R1:{i}", "doc", "x" * 2000) for i in range(7)]
    bs = extract.make_batches(cs)
    assert [len(b) for b in bs] == [3, 3, 1]


def con_at(tmp_path: Path) -> sqlite3.Connection:
    return db.connect(tmp_path / "t.db")


def add_fact(
    con: sqlite3.Connection, obj: str, sources: list[str], pred: str = "visible_to"
) -> int:
    cur = con.execute(
        "INSERT INTO fact(subj, pred, obj, confidence, valid_from, status, created_by) "
        "VALUES ('public memo', ?, ?, 0.7, 'R1', 'current', 'ingest')",
        (pred, obj),
    )
    fid = int(cur.lastrowid or 0)
    for s in sources:
        con.execute("INSERT INTO fact_evidence VALUES (?,?,?)", (fid, s, "q"))
        # evidence counts only while its source exists, so the source needs a node
        con.execute("INSERT OR IGNORE INTO node(id, type, name, attrs) VALUES (?, 'Source', ?, ?)",
                    (s, s, json.dumps({"release": "R1", "kind": s.split(":")[0]})))  # fmt: skip
    return fid


def status(con: sqlite3.Connection, fid: int) -> str:
    return str(con.execute("SELECT status FROM fact WHERE id = ?", (fid,)).fetchone()[0])


def test_conflict_winner_by_belief_order(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    doc = add_fact(con, "guest: yes", ["doc:R1:a#x"])
    live = add_fact(con, "guest: no", ["live:R1:pub:guest:g"])
    stats = conflicts.detect(con, "R1")
    assert stats["with_winner"] == 1
    row = con.execute("SELECT winner, rule_applied FROM conflict").fetchone()
    assert row[0] == live and row[1] == conflicts.RULE_DOES
    assert status(con, doc) == "conflicted" and status(con, live) == "current"


def test_conflict_tie_marks_both(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    a = add_fact(con, "guest: yes", ["code:R1:c1", "doc:R1:a#x"])
    b = add_fact(con, "guest: no", ["code:R1:c2", "pr:#9"])
    conflicts.detect(con, "R1")
    assert con.execute("SELECT winner FROM conflict").fetchone()[0] is None
    assert status(con, a) == status(con, b) == "conflicted"


def test_same_type_and_set_predicates_do_not_conflict(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    add_fact(con, "guest: yes", ["doc:R1:a#x"])
    add_fact(con, "guest: no", ["doc:R1:b#y"])
    add_fact(con, "rss feed", ["doc:R1:a#x"], pred="exposes_via")
    add_fact(con, "api", ["live:R1:pub:guest:g"], pred="exposes_via")
    stats = conflicts.detect(con, "R1")
    assert stats["pairs"] == 0 and stats["same_types_skipped"] == 1


def test_conflicts_run_is_idempotent(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    add_fact(con, "guest: yes", ["doc:R1:a#x"])
    add_fact(con, "guest: no", ["live:R1:pub:guest:g"])
    first = conflicts.run(con, "R1")["conflict_rows"]
    second = conflicts.run(con, "R1")["conflict_rows"]
    assert first == second == 1
    n = con.execute("SELECT COUNT(*) FROM fact WHERE status = 'conflicted'").fetchone()[0]
    assert n == 1


def test_run_ingest_idempotent_and_counts_drops(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    chunks = [extract.Chunk("doc:R1:a#x", "doc", TEXTS["doc:R1:a#x"])]
    good = item(span="Private memos are owner only.", subj="private memo", obj="guest: no")
    bad = item(pred="nope")

    def fake(reqs: list[dict[str, str]]) -> list[str]:
        return [json.dumps([good, bad]) for _ in reqs]

    a = extract.run_ingest(con, "R1", runner=fake, chunks=chunks)
    b = extract.run_ingest(con, "R1", runner=fake, chunks=chunks)
    assert a["facts"] == b["facts"] == 1
    assert a["drops"] == {"pred_not_in_vocabulary": 1}
    assert con.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM fact_evidence").fetchone()[0] == 1


def test_run_ingest_reports_bad_json_batch(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    chunks = [extract.Chunk("doc:R1:a#x", "doc", "t")]
    out = extract.run_ingest(con, "R1", runner=lambda r: ["not json"] * len(r), chunks=chunks)
    assert out["drops"] == {"batch_bad_json": 1} and out["facts"] == 0


def test_live_facts_from_observations_and_idempotence(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    for mode, st in (("pub", 200), ("priv", 401)):
        insert_observation(con, make_obs(
            release="R1", mode=mode, actor="guest", label="get_memo_public",
            request="GET /api/v1/memos/abc", status=st, body="{}",
        ))  # fmt: skip
    r1 = livefacts.run_live(con, "R1")
    r2 = livefacts.run_live(con, "R1")
    assert r1["facts"] == r2["facts"] == 2
    rows = con.execute("SELECT subj, obj, created_by FROM fact ORDER BY id").fetchall()
    assert rows == [("public memo", "guest: yes", "ingest"),
                    ("public memo in private mode", "guest: no", "ingest")]  # fmt: skip
    ev = con.execute("SELECT source_id, span FROM fact_evidence ORDER BY rowid").fetchall()
    assert ev[0] == (
        "ui:R1:pub:guest:get_memo_public",
        "GET /api/v1/memos/abc as guest (pub) -> 200",
    )


def test_free_text_single_predicates_are_not_compared(tmp_path: Path) -> None:
    con = con_at(tmp_path)
    add_fact(con, "15 minutes", ["doc:R1:a#x"], pred="expires_after")
    add_fact(con, "access token duration", ["code:R1:c"], pred="expires_after")
    assert conflicts.detect(con, "R1")["pairs"] == 0
