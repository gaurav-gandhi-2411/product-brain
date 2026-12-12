from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fixture_db import CODE_A, DOC_R2, LIVE_PROT, LIVE_R2, OLD_ONLY_LIVE, SHARING, build

from brain import retrieve as rt


@pytest.fixture()
def r(tmp_path: Path) -> rt.Retriever:
    p = build(tmp_path / "t.db")
    return rt.Retriever(p, code_root=tmp_path / "raw")


def test_release_ok_bounds() -> None:
    assert rt.release_ok("R1", None, "R1")
    assert rt.release_ok("R1", "R2", "R1")
    assert rt.release_ok("R1", "R1", "R1")  # valid_to is the last release it holds
    assert not rt.release_ok("R1", "R1", "R2")
    assert rt.release_ok("R1", "R2", "R2")
    assert not rt.release_ok("R2", None, "R1")
    assert rt.release_ok("R2", None, "R2")


def test_as_of_r1_never_returns_r2_facts_or_expired(r: rt.Retriever) -> None:
    hits = r.graph("space memo visible protected rss feed", ["R1"])
    ids = {h.meta["fact_id"] for h in hits if h.kind == "fact"}
    assert 2 not in ids  # valid_from R2
    assert {1, 3} <= ids  # retired at R1 still answers R1
    for h in hits:
        if h.kind == "fact":
            assert rt.release_ok(h.meta["valid_from"], h.meta["valid_to"], "R1")


def test_as_of_r2_drops_facts_that_ended(r: rt.Retriever) -> None:
    hits = r.graph("space memo visible protected rss feed", ["R2"])
    ids = {h.meta["fact_id"] for h in hits if h.kind == "fact"}
    assert 2 in ids
    assert not ({1, 3} & ids)


def test_two_releases_are_tagged(r: rt.Retriever) -> None:
    hits = r.text("memo read", ["R1", "R2"])
    assert {h.release for h in hits} == {"R1", "R2"}
    assert all(h.source_id.split(":")[1] == h.release for h in hits)
    assert {SHARING, DOC_R2, LIVE_R2, LIVE_PROT} <= {h.source_id for h in hits}


def test_conflicted_facts_carry_their_conflict_row(r: rt.Retriever) -> None:
    hits = [h for h in r.graph("private memo admin", ["R1"]) if h.meta.get("conflict")]
    assert {h.meta["fact_id"] for h in hits} == {4, 5}
    c = hits[0].meta["conflict"]
    assert c["equal_rank"] is True and c["winner"] is None and "admin read" in c["note"]


def test_no_memory_hides_corrections(tmp_path: Path) -> None:
    p = build(tmp_path / "m.db")
    on = rt.Retriever(p, memory=True).graph("correction note private memo", ["R1"])
    off = rt.Retriever(p, memory=False).graph("correction note private memo", ["R1"])
    assert 6 in {h.meta.get("fact_id") for h in on}
    assert 6 not in {h.meta.get("fact_id") for h in off}
    assert any(h.kind == "procedure" for h in rt.Retriever(p).graph("share memo friend", ["R1"]))
    assert not any(h.kind == "procedure" for h in rt.Retriever(p, memory=False).graph(
        "share memo friend", ["R1"]))  # fmt: skip


def test_no_memory_also_hides_query_time_facts(tmp_path: Path) -> None:
    p = build(tmp_path / "q.db")  # fact 2 is created_by live; crawl facts are ingest
    q = "space memo visible protected"
    on = {h.meta.get("fact_id") for h in rt.Retriever(p, memory=True).graph(q, ["R2"])}
    off = {h.meta.get("fact_id") for h in rt.Retriever(p, memory=False).graph(q, ["R2"])}
    assert 2 in on and 2 not in off
    kept = {h.meta.get("fact_id") for h in rt.Retriever(p, memory=False).graph(q, ["R1"])}
    assert 1 in kept


def test_text_route_serves_crawl_rows_as_ui_and_ignores_live_prefix(r: rt.Retriever) -> None:
    hits = r.text("protected memo bob", ["R1"], ["ui"])
    assert hits and {h.kind for h in hits} == {"ui"}
    assert all(h.source_id.startswith("ui:R1:") for h in hits)
    assert r.text("protected memo bob", ["R1"], ["live_observation"]) == []


def test_probe_is_returned_as_absence_evidence(r: rt.Retriever) -> None:
    hits = r.graph("how do I create a space ui", ["R1"])
    probes = [h for h in hits if h.kind == "probe"]
    assert probes and probes[0].source_id.startswith("probe:")
    assert probes[0].meta["result"] == "not_found"


def test_text_route_masks_tokens(tmp_path: Path) -> None:
    from brain import db

    p = build(tmp_path / "k.db")
    con = db.connect(p)
    db.add_source(con, source_id="ui:R1:pub:guest:tok", release="R1", kind="ui",
                  path="x", title="tok", text="GET /file?share_token=SECRETabc123 -> 200")  # fmt: skip
    con.commit()
    con.close()
    hits = rt.Retriever(p).text("share_token file", ["R1"])
    assert hits and all("SECRETabc123" not in h.text for h in hits)


def test_code_rg_python_fallback_maps_to_chunk(tmp_path: Path, monkeypatch: Any) -> None:
    p = build(tmp_path / "c.db")
    root = tmp_path / "raw" / "code_R1" / "server"
    root.mkdir(parents=True)
    (root / "a.go").write_text("package x\nfunc CheckA() {\n  return Visibility\n}\n", "utf-8")
    monkeypatch.setattr(rt.shutil, "which", lambda _: None)
    hits = rt.Retriever(p, code_root=tmp_path / "raw").code_rg("Visibility", ["R1"])
    assert [h.source_id for h in hits] == [CODE_A]
    assert hits[0].meta["line"] == 3 and hits[0].text.startswith("server/a.go:3:")


def test_image_route_and_live_fake(tmp_path: Path) -> None:
    from brain import db

    p = build(tmp_path / "i.db")
    con = db.connect(p)
    db.add_source(con, source_id="ui:R1:pub:guest:explore", release="R1", kind="ui",
                  path="/explore", title="guest at /explore", text="Explore public memos")  # fmt: skip
    con.execute("INSERT INTO image(source_id, route, role, release, caption, dom_hash, path) "
                "VALUES ('ui:R1:pub:guest:explore', '/explore', 'guest', 'R1', 'cap', 'h', 'x.jpg')")  # fmt: skip
    con.commit()
    con.close()

    def fake(goal: str, role: str, release: str, mode: str) -> dict[str, Any]:
        return {
            "observations": [{"source_id": f"live:{release}:r1:1", "text": goal}],
            "error": None,
        }

    r = rt.Retriever(p, investigator=fake)
    img = r.run({"route": "image", "query": "explore memos", "role": "guest"}, ["R1"])
    assert img.hits[0].meta["route"] == "/explore"
    assert r.run({"route": "image", "query": "explore", "role": "admin"}, ["R1"]).hits == []
    lv = r.run({"route": "live", "query": "open it", "role": "guest"}, ["R1", "R2"])
    assert [h.release for h in lv.hits] == ["R1", "R2"] and lv.hits[0].kind == "live_observation"
    stub = rt.Retriever(p).run({"route": "live", "query": "x"}, ["R1"])
    assert stub.hits == [] and "not built" in (stub.error or "")
    assert rt.Retriever(p).run({"route": "nope"}, ["R1"]).error


def test_label_index_finds_observation_by_scenario_words(r: rt.Retriever) -> None:
    hits = r._by_label(rt.fts_query("protected memo bob"), "R1", 3)
    assert [h.source_id for h in hits] == [LIVE_PROT]
    assert r._by_label(rt.fts_query("protected"), "R2", 3) == []


def test_old_only_text_hit_is_release_scoped(r: rt.Retriever) -> None:
    ids = {h.source_id for h in r.text("rss feed served", ["R2"])}
    assert OLD_ONLY_LIVE not in ids
