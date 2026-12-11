from __future__ import annotations

import json

import pytest

from brain import db
from brain.live import conflicts, uiprobes
from brain.live.records import (
    caption,
    clear_live,
    dom_hash,
    excerpt,
    insert_observation,
    insert_probe,
    insert_screenshot,
    make_obs,
)


def _obs(label: str = "x", status: int = 200, body: str = "ok") -> dict:
    return make_obs(
        release="R1", mode="pub", actor="guest", label=label, request="GET /a", status=status,
        body=body, at="2026-12-11T00:00:00Z",
    )  # fmt: skip


def test_obs_id_is_stable_and_excerpt_capped() -> None:
    o = _obs("get_memo", body="a  b\n" * 400)
    assert o["id"] == "live:R1:pub:guest:get_memo"
    assert len(o["body_excerpt"]) <= 300
    assert "\n" not in o["body_excerpt"]
    assert excerpt("  hi   there ") == "hi there"


def test_dom_hash_ignores_whitespace_and_case() -> None:
    a = dom_hash("Sign in\n\n  Welcome   back")
    b = dom_hash("sign in welcome back ")
    assert a == b
    assert a != dom_hash("sign in welcome")


def test_caption_is_deterministic() -> None:
    c = caption("Memos", "Explore", "guest", "/explore")
    assert c == caption("Memos", "Explore", "guest", "/explore")
    assert "guest at /explore" in c


def test_insert_is_idempotent_after_clear(tmp_path) -> None:
    con = db.connect(tmp_path / "t.db")
    shot = {
        "id": "ui:R1:pub:guest:home", "release": "R1", "mode": "pub", "role": "guest",
        "route": "/", "caption": "c", "dom_hash": dom_hash("x"), "path": "out/screens/R1/a.jpg",
        "dom_text": "hello", "at": "t",
    }  # fmt: skip
    for _ in range(2):
        clear_live(con, "R1")
        insert_observation(con, _obs())
        insert_screenshot(con, shot)
        insert_probe(con, release="R1", question="q", sources=["a"], result="not_found")
    con.commit()
    assert con.execute("SELECT count(*) FROM image").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM probe").fetchone()[0] == 1
    kinds = dict(con.execute("SELECT kind, count(*) FROM text_fts GROUP BY kind").fetchall())
    assert kinds == {"live_observation": 1, "ui": 1}
    n = con.execute("SELECT count(*) FROM node WHERE type = 'Source'").fetchone()[0]
    assert n == 2


def test_probe_rejects_unknown_result(tmp_path) -> None:
    con = db.connect(tmp_path / "t.db")
    with pytest.raises(ValueError):
        insert_probe(con, release="R1", question="q", sources=[], result="maybe")


def test_ui_probe_not_found_when_no_space_word() -> None:
    shots = [
        {"id": "ui:R1:pub:admin:home", "mode": "pub", "role": "admin", "dom_text": "Home Explore"},
        {"id": "ui:R1:pub:admin:setting_system", "mode": "pub", "role": "admin",
         "dom_text": "Disallow user registration"},
    ]  # fmt: skip
    res = {p["question"]: p["result"] for p in uiprobes.derive_ui_probes(shots)}
    assert res["space ui in sidebar or settings (pub)"] == "not_found"
    assert res["admin setting to disable public visibility (pub)"] == "not_found"


def test_conflict_c3_needs_both_observations() -> None:
    f = _obs("ui_share_private_files", status=401, body="401 /file/x")
    f["id"] = "live:R1:pub:guest:ui_share_private_files"
    ok = _obs("file_private_with_own_share", status=200)
    assert conflicts.detect("R1", [f], [], []) == []
    found = conflicts.detect("R1", [f, ok], [], [])
    assert [c["id"] for c in found] == ["C3"]
    assert json.dumps(found[0]["evidence"])
