from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from brain import db, delta, reconcile, update
from brain.extract import Draft, insert_draft
from brain.ontology import norm_entity, norm_obj

UNCH_1 = "doc:R1:usage/a.mdx#unch"
CHG_1 = "doc:R1:usage/a.mdx#chg"
GONE_1 = "doc:R1:usage/a.mdx#gone"
ADM_1 = "ui:R1:pub:admin:get_memo_private"
ISSUE = "issue:#5"
CHG_2_TEXT = (
    "Signed-in users can read protected memos. A share link exposes the content of the memo."
)
NEW_2_TEXT = "Only owners can create share links."


def src(con: sqlite3.Connection, sid: str, rel: str, kind: str, text: str, **a: Any) -> None:
    path = sid.split(":", 2)[2].split("#")[0] if kind == "doc" else sid
    db.add_source(con, source_id=sid, release=rel, kind=kind, path=path, title=sid, text=text,
                  attrs=a or None)  # fmt: skip


def fact(con: sqlite3.Connection, s: str, p: str, o: str, ev: list[str]) -> int:
    d = Draft(norm_entity(s), p, norm_obj(p, o), [(e, f"span of {e}") for e in ev])
    return insert_draft(con, d, "R1", "ingest")


def make(tmp_path: Path) -> tuple[sqlite3.Connection, dict[str, int]]:
    con = db.connect(tmp_path / "u.db")
    src(con, UNCH_1, "R1", "doc", "Guests can read public memos.")
    src(con, "doc:R2:usage/a.mdx#unch", "R2", "doc", "Guests can read public memos.")
    src(con, CHG_1, "R1", "doc", "Old words about protected memos.")
    src(con, "doc:R2:usage/a.mdx#chg", "R2", "doc", CHG_2_TEXT)
    src(con, GONE_1, "R1", "doc", "Share links hide relations.")
    src(con, "doc:R2:usage/a.mdx#new", "R2", "doc", NEW_2_TEXT)
    src(con, ADM_1, "R1", "ui", "GET /api/v1/memos/<id> as admin (pub) -> 403", mode="pub",
        actor="admin", status=403)  # fmt: skip
    src(con, ADM_1.replace("R1", "R2"), "R2", "ui", "GET /api/v1/memos/<id> as admin (pub) -> 200",
        mode="pub", actor="admin", status=200)  # fmt: skip
    src(con, ISSUE, "R1", "issue", "Cannot disable public memos")
    ids = {
        "twin": fact(con, "public memo", "visible_to", "guest: yes", [UNCH_1]),
        "extend": fact(con, "public memo", "visible_to", "signed-in user: yes", [CHG_1]),
        "gone": fact(con, "share link", "share_link_hides", "relations", [GONE_1]),
        "flip": fact(con, "private memo", "visible_to", "admin: no", [ADM_1]),
        "rescue": fact(con, "share link", "share_link_exposes", "memo content", [CHG_1]),
        "issue": fact(con, "public memo", "reported_issue", "cannot disable it", [ISSUE]),
    }
    con.commit()
    return con, ids


def llm_fake(reqs: list[dict[str, Any]]) -> list[str]:
    """What the model says about the two touched doc sections, spans copied from their text."""
    items = [
        {"subj": "public memo", "pred": "visible_to", "obj": "signed-in user: yes",
         "source_id": "doc:R2:usage/a.mdx#chg", "span": "Signed-in users can read protected memos."},
        {"subj": "share link", "pred": "share_link_exposes", "obj": "content of the memo",
         "source_id": "doc:R2:usage/a.mdx#chg", "span": "A share link exposes the content of the memo."},
        {"subj": "private memo", "pred": "can_create_share_link", "obj": "memo owner: yes",
         "source_id": "doc:R2:usage/a.mdx#new", "span": NEW_2_TEXT},
    ]  # fmt: skip
    return [json.dumps(items) for _ in reqs]


class CanonFake:
    """Puts every fact of every group into one class, which is what a paraphrase looks like."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, reqs: list[dict[str, Any]]) -> list[str]:
        self.calls += len(reqs)
        out = []
        for r in reqs:
            groups = []
            for part in r["prompt"].split("### group ")[1:]:
                ids = [int(i) for i in re.findall(r"^- (\d+):", part, re.MULTILINE)]
                # opposite-polarity facts stay apart, one class each, like the real model
                one = "yes" in part and "no" in part
                cls = (
                    [{"ids": [i], "canonical_object": "x"} for i in ids]
                    if one
                    else [{"ids": ids, "canonical_object": "memo content"}]
                )
                groups.append({"group": int(part.split("\n", 1)[0]), "classes": cls})
            out.append(json.dumps(groups))
        return out


def row(con: sqlite3.Connection, fid: int) -> tuple[Any, ...]:
    return con.execute("SELECT obj, valid_from, valid_to, status FROM fact WHERE id = ?",
                       (fid,)).fetchone()  # fmt: skip


def sources_of(con: sqlite3.Connection, fid: int) -> set[str]:
    return {s for (s,) in con.execute("SELECT source_id FROM fact_evidence WHERE fact_id = ?",
                                      (fid,))}  # fmt: skip


def test_update_extends_adds_retires_and_rescues(tmp_path: Path) -> None:
    con, ids = make(tmp_path)
    cf = CanonFake()
    s = update.run(con, runner=llm_fake, canon_runner=cf, out_dir=None)
    # unchanged twin keeps the fact alive, same span, nothing else changes
    assert sources_of(con, ids["twin"]) == {UNCH_1, "doc:R2:usage/a.mdx#unch"}
    assert row(con, ids["twin"])[2:] == (None, "current")
    # changed source, same triple again: extended, not duplicated
    assert "doc:R2:usage/a.mdx#chg" in sources_of(con, ids["extend"])
    assert row(con, ids["extend"])[2] is None
    # a removed section and a flipped observation end at R1, with their evidence kept
    assert row(con, ids["gone"])[2:] == ("R1", "retired") and sources_of(con, ids["gone"]) == {
        GONE_1
    }
    assert row(con, ids["flip"])[2:] == ("R1", "retired") and sources_of(con, ids["flip"]) == {
        ADM_1
    }
    new = con.execute(
        "SELECT id FROM fact WHERE valid_from = 'R2' AND obj = 'admin: yes'"
    ).fetchone()
    assert new and sources_of(con, new[0]) == {ADM_1.replace("R1", "R2")}
    # the paraphrase became a new fact, canon folded it into the R1 fact, so it was rescued
    assert row(con, ids["rescue"])[2:] == (None, "current")
    assert "doc:R2:usage/a.mdx#chg" in sources_of(con, ids["rescue"])
    assert con.execute("SELECT COUNT(*) FROM fact_merge").fetchone()[0] == 1
    # issues outside the window stay
    assert row(con, ids["issue"])[2:] == (None, "current")
    c = s["counts"]
    assert (c["retired"], c["rescued_by_canon"], c["retirement_candidates"]) == (2, 1, 3)
    assert c["carried_via"] == {
        "re_extracted": 2,
        "unchanged_twin_only": 1,
        "carried_issue_only": 1,
    }
    assert c["facts_valid_at_from"] == 6 and c["facts_valid_at_to"] == 6
    assert cf.calls == 1 and s["phases"]["canon"]["classes_merged"] == 1
    assert update.check_staleness(con) == {"current_without_support": [], "as_of_mismatch": [],
                                           "retired_malformed": []}  # fmt: skip


def test_rerun_changes_nothing_and_asks_nothing(tmp_path: Path) -> None:
    con, _ = make(tmp_path)
    first = update.run(con, runner=llm_fake, canon_runner=CanonFake(), out_dir=None)
    snap = con.execute("SELECT id, obj, valid_from, valid_to, status, confidence FROM fact "
                       "ORDER BY id").fetchall()  # fmt: skip
    ev = con.execute("SELECT fact_id, source_id FROM fact_evidence ORDER BY fact_id, source_id")
    ev_first = ev.fetchall()
    cf = CanonFake()
    second = update.run(con, runner=llm_fake, canon_runner=cf, out_dir=None)
    assert cf.calls == 0 and second["phases"]["canon"]["groups"] == 0
    assert second["counts"] == first["counts"]
    assert con.execute("SELECT id, obj, valid_from, valid_to, status, confidence FROM fact "
                       "ORDER BY id").fetchall() == snap  # fmt: skip
    again = con.execute("SELECT fact_id, source_id FROM fact_evidence ORDER BY fact_id, source_id")
    assert again.fetchall() == ev_first


def test_a_failed_batch_stops_before_anything_is_retired(tmp_path: Path) -> None:
    con, ids = make(tmp_path)

    def down(reqs: list[dict[str, Any]]) -> list[Any]:
        return [RuntimeError("usage limit") for _ in reqs]

    with pytest.raises(update.UpdateIncompleteError):
        update.run(con, runner=down, canon_runner=CanonFake(), out_dir=None)
    assert row(con, ids["gone"])[2:] == (None, "current")


def test_triple_index_finds_a_paraphrase_that_canon_folded_in(tmp_path: Path) -> None:
    con, ids = make(tmp_path)
    update.run(con, runner=llm_fake, canon_runner=CanonFake(), out_dir=None)
    idx = reconcile.triple_index(con, "R2")
    key = (
        "share link",
        "share_link_exposes",
        norm_obj("share_link_exposes", "content of the memo"),
    )
    assert idx[key] == ids["rescue"]


def test_retire_keeps_rows_and_unsupported_lists_only_old_facts(tmp_path: Path) -> None:
    con, ids = make(tmp_path)
    old, new = delta.load(con, "R1"), delta.load(con, "R2")
    delta.mark_nodes(con, delta.classify(old, new), old, new)
    assert reconcile.extend_unchanged(con, "R2") == {"rows": 1, "facts": 1}
    cands = reconcile.unsupported(con, "R2")
    assert sorted(cands) == sorted([ids["extend"], ids["gone"], ids["flip"], ids["rescue"]])
    out = reconcile.retire(con, "R2", cands)
    assert sorted(out["retired"]) == sorted(cands) and out["rescued"] == 0
    n = con.execute("SELECT COUNT(*) FROM fact_evidence WHERE fact_id = ?", (ids["gone"],))
    assert n.fetchone()[0] == 1
