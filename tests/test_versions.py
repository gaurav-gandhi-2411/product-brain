from __future__ import annotations

from pathlib import Path

from brain import db, versions
from brain import slice as sl


def _con(tmp_path: Path):
    return db.connect(tmp_path / "t.db")


def test_hash_ignores_whitespace_and_relative_time() -> None:
    a = versions.content_hash("Posted  14 minutes ago\nby alice", "screenshot")
    b = versions.content_hash("Posted 2 hours ago by alice", "screenshot")
    assert a == b
    assert versions.content_hash("in 7 days", "doc") != versions.content_hash("in 14 days", "doc")
    # a bare "7 days" in prose is not a relative time
    assert versions.content_hash("7 days", "screenshot") != versions.content_hash(
        "9 days", "screenshot"
    )


def test_hash_strips_iso_times_for_ui_only() -> None:
    t1, t2 = "created 2026-12-11T10:00:00Z", "created 2026-12-12T09:30:01Z"
    assert versions.content_hash(t1, "ui") == versions.content_hash(t2, "ui")
    assert versions.content_hash(t1, "doc") != versions.content_hash(t2, "doc")


def test_observation_hash_ignores_random_ids_and_json_spacing() -> None:
    r1 = 'GET /api/v1/memos/7UJsGUuVPSUbbcnUPwrrLe as alice (pub) -> 200\n{"a":1, "b":"x"}'
    r2 = 'GET /api/v1/memos/SNJVf6adUmwEqYFSVDxL9G as alice (pub) -> 200\n{"a":1,"b":"x"}'
    assert versions.content_hash(r1, "ui") == versions.content_hash(r2, "ui")
    # a status change is still a change
    assert versions.content_hash(r1, "ui") != versions.content_hash(r2.replace("200", "403"), "ui")
    # past the cap the tail is ignored: R2 prints fewer spaces so it fits more into 300 chars
    pad = "x" * versions.OBS_CHARS
    assert versions.content_hash(r1 + pad + "z", "ui") == versions.content_hash(
        r1 + pad + "y", "ui"
    )


def test_issue_hash_ignores_release_label() -> None:
    a = versions.content_hash("t\n\nstate at R1: open\nbody", "issue")
    b = versions.content_hash("t\n\nstate at R2: open\nbody", "issue")
    c = versions.content_hash("t\n\nstate at R2: closed\nbody", "issue")
    assert a == b != c


def test_source_key_follows_renames() -> None:
    r1 = versions.source_key(
        "code:R1:server/router/api/v1/memo_service.go@abc1234#MemoService.GetMemo", "code", "R1",
        {"path": "server/router/api/v1/memo_service.go", "symbol": "MemoService.GetMemo"},
    )  # fmt: skip
    r2 = versions.source_key(
        "code:R2:server/api/v1/memo_service.go@def5678#MemoService.GetMemo", "code", "R2",
        {"path": "server/api/v1/memo_service.go", "symbol": "MemoService.GetMemo"},
    )  # fmt: skip
    assert r1 == r2 == "code:server/router/api/v1/memo_service.go#MemoService.GetMemo"
    assert sl.to_canon("R2", "core/access/memo.go") == "core/access/memo.go"
    assert sl.to_canon("R2", "api/latest/memoservice/GetSharedMemo.mdx") == (
        "api/0-28/memoservice/GetMemoByShare.mdx"
    )


def test_ui_and_screenshot_keys_do_not_collide() -> None:
    obs = versions.source_key("ui:R2:pub:guest:rss_explore~http", "ui", "R2", {})
    shot = versions.source_key("ui:R2:pub:guest:rss_explore", "screenshot", "R2", {})
    assert obs == "ui:pub:guest:rss_explore~http"
    assert shot == "shot:pub:guest:rss_explore"


def test_add_source_records_version_and_clear_removes_it(tmp_path: Path) -> None:
    con = _con(tmp_path)
    db.add_source(con, source_id="doc:R1:usage/memos.mdx#intro", release="R1", kind="doc",
                  path="usage/memos.mdx", title="t", text="hello   world")  # fmt: skip
    row = con.execute("SELECT source_key, node_id, content_hash FROM source_version").fetchone()
    assert row[0] == "doc:usage/memos.mdx#intro"
    assert row[2] == versions.content_hash("hello world")
    db.clear_kind(con, "R1", "doc")
    assert con.execute("SELECT COUNT(*) FROM source_version").fetchone()[0] == 0


def test_backfill_is_idempotent(tmp_path: Path) -> None:
    con = _con(tmp_path)
    db.add_source(con, source_id="issue:#7", release="R1", kind="issue", path="#7", title="t",
                  text="t\n\nstate at R1: closed")  # fmt: skip
    db.add_source(con, source_id="test:R1:a_test.go#TestX", release="R1", kind="test",
                  path="a_test.go", title="t", text="TestX", attrs={"symbol": "TestX"})  # fmt: skip
    con.execute("DELETE FROM source_version")
    assert versions.backfill(con, "R1") == 2
    first = con.execute("SELECT * FROM source_version ORDER BY source_key").fetchall()
    assert versions.backfill(con, "R1") == 2
    assert con.execute("SELECT * FROM source_version ORDER BY source_key").fetchall() == first
