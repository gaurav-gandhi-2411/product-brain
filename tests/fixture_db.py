from __future__ import annotations

import json
from pathlib import Path

from brain import db, retrieve

SHARING = "doc:R1:usage/sharing.mdx#visibility-levels"
LIVE_PROT = "ui:R1:pub:bob:get_memo_protected"
CODE_A = "code:R1:server/a.go@aaaaaaa#CheckA"
CODE_B = "code:R1:server/b.go@bbbbbbb#CheckB"
DOC_R2 = "doc:R2:usage/spaces.mdx#spaces"
LIVE_R2 = "ui:R2:pub:bob:get_space_memo"
OLD_ONLY_LIVE = "ui:R1:pub:guest:rss_explore"


def _fact(
    con, fid, subj, pred, obj, conf, vf, vt, status, by, evidence: list[tuple[str, str]]
) -> None:
    con.execute(
        "INSERT INTO fact(id, subj, pred, obj, confidence, valid_from, valid_to, status, "
        "created_by) VALUES (?,?,?,?,?,?,?,?,?)",
        (fid, subj, pred, obj, conf, vf, vt, status, by),
    )
    for sid, span in evidence:
        con.execute("INSERT INTO fact_evidence VALUES (?,?,?)", (fid, sid, span))


def build(path: Path) -> Path:
    """Two releases, one fact removed in R2, one added in R2, one equal-rank conflict."""
    con = db.connect(path)
    src = [
        (SHARING, "R1", "doc", "usage/sharing.mdx", "Sharing > Visibility levels",
         "PROTECTED: any signed-in user on the instance can read it"),
        (LIVE_PROT, "R1", "ui", "GET /api/v1/memos/<id>", "pub/bob: get protected",
         "GET /api/v1/memos/<id> as bob (pub) -> 200"),
        (OLD_ONLY_LIVE, "R1", "ui", "GET /explore/rss.xml", "pub/guest: rss",
         "GET /explore/rss.xml as guest (pub) -> 200 RSS feed served"),
        (DOC_R2, "R2", "doc", "usage/spaces.mdx", "Spaces", "A SPACE memo is readable by members"),
        (LIVE_R2, "R2", "ui", "GET /api/v1/memos/<id>", "pub/bob: get space memo",
         "GET /api/v1/memos/<id> as bob (pub) -> 403"),
        (CODE_A, "R1", "code", "server/a.go", "server/a.go CheckA", "func CheckA() { Visibility }"),
        (CODE_B, "R1", "code", "server/b.go", "server/b.go CheckB", "func CheckB() { Visibility }"),
    ]  # fmt: skip
    for sid, rel, kind, p, title, text in src:
        db.add_source(con, source_id=sid, release=rel, kind=kind, path=p, title=title, text=text,
                      attrs={"line": 1} if kind == "code" else None)  # fmt: skip
    _fact(con, 1, "protected memo", "visible_to", "guest: no", 0.95, "R1", "R1", "retired", "ingest",
          [(LIVE_PROT, "as bob -> 200")])  # fmt: skip
    _fact(con, 2, "space memo", "visible_to", "non-member: no", 0.95, "R2", None, "current",
          "live", [(LIVE_R2, "as bob -> 403")])  # fmt: skip
    _fact(con, 3, "rss feed", "exposes_via", "public memos", 0.95, "R1", "R1", "retired", "ingest",
          [(OLD_ONLY_LIVE, "rss -> 200")])  # fmt: skip
    _fact(con, 4, "private memo", "visible_to", "admin: yes", 0.85, "R1", None, "conflicted",
          "ingest", [(CODE_A, "Role admin may read")])  # fmt: skip
    _fact(con, 5, "private memo", "visible_to", "admin: no", 0.85, "R1", None, "conflicted",
          "ingest", [(CODE_B, "only creator may read")])  # fmt: skip
    _fact(con, 6, "private memo", "needs", "correction note", 0.9, "R1", None, "current",
          "correction", [(SHARING, "fixed by a person")])  # fmt: skip
    con.execute(
        "INSERT INTO conflict(fact_a, fact_b, rule_applied, winner, note, release) VALUES "
        "(4, 5, 'equal rank: no winner, both conflicted', NULL, "
        "'admin read of private memo: yes vs no', 'R1')"
    )
    con.execute(
        "INSERT INTO probe(question_sig, release, sources_checked, result, at) VALUES "
        "('live:space create ui exists (pub)', 'R1', ?, 'not_found', 'now')",
        (json.dumps([OLD_ONLY_LIVE]),),
    )
    con.execute(
        "INSERT INTO node(id, type, name, attrs) VALUES ('proc:1', 'Procedure', "
        "'share a memo with a friend', ?)",
        (json.dumps({"release": "R1", "text": "open the memo share dialog and copy the link"}),),
    )
    con.commit()
    con.close()
    retrieve.ensure_fact_fts(path)
    return path
