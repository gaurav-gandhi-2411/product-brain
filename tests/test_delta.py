from __future__ import annotations

import json
from pathlib import Path

from brain import db, delta


def _doc(con, rel: str, page: str, slug: str, text: str) -> None:
    db.add_source(
        con, source_id=f"doc:{rel}:{page}#{slug}", release=rel, kind="doc", path=page,
        title="t", text=text,
    )  # fmt: skip


def _fixture(tmp_path: Path):
    con = db.connect(tmp_path / "t.db")
    _doc(con, "R1", "usage/a.mdx", "same", "one\ntwo")
    _doc(con, "R2", "usage/a.mdx", "same", "one   two".replace("one   two", "one\ntwo"))
    _doc(con, "R1", "usage/a.mdx", "edit", "x\ny\nz")
    _doc(con, "R2", "usage/a.mdx", "edit", "x\nY\nZ\nw")
    _doc(con, "R1", "integrations/rss.mdx", "gone", "rss")
    _doc(con, "R2", "usage/spaces.mdx", "new", "a long new section about spaces")
    # a renamed code file keys to its R1 path, so it is unchanged rather than removed + added
    for rel, path in (("R1", "server/router/api/v1/x.go"), ("R2", "server/api/v1/x.go")):
        db.add_source(
            con, source_id=f"code:{rel}:{path}@abc1234#F", release=rel, kind="code", path=path,
            title="t", text="func F() {}", attrs={"symbol": "F"},
        )  # fmt: skip
    return con


def test_classify_counts_each_class_once(tmp_path: Path) -> None:
    con = _fixture(tmp_path)
    res = delta.classify(delta.load(con, "R1"), delta.load(con, "R2"))
    assert res["doc"]["unchanged"] == ["doc:usage/a.mdx#same"]
    assert res["doc"]["changed"] == ["doc:usage/a.mdx#edit"]
    assert res["doc"]["removed"] == ["doc:integrations/rss.mdx#gone"]
    assert res["doc"]["added"] == ["doc:usage/spaces.mdx#new"]
    assert res["code"]["unchanged"] == ["code:server/router/api/v1/x.go#F"]
    assert res["code"]["added"] == res["code"]["removed"] == []


def test_top_changed_ranks_by_differing_lines(tmp_path: Path) -> None:
    con = _fixture(tmp_path)
    old, new = delta.load(con, "R1"), delta.load(con, "R2")
    top = delta.top_changed(con, ["doc:usage/a.mdx#edit"], old, new, "R1", "R2")
    assert top[0]["lines"] == 5  # y, z removed; Y, Z, w added
    added = delta.top_added(con, ["doc:usage/spaces.mdx#new"], new, "R2")
    assert added[0]["chars"] == len("a long new section about spaces")


def test_mark_nodes_links_unchanged_to_r1_and_is_idempotent(tmp_path: Path) -> None:
    con = _fixture(tmp_path)
    old, new = delta.load(con, "R1"), delta.load(con, "R2")
    res = delta.classify(old, new)
    for _ in range(2):
        delta.mark_nodes(con, res, old, new)
    a = json.loads(con.execute("SELECT attrs FROM node WHERE id = 'doc:R2:usage/a.mdx#same'")
                   .fetchone()[0])  # fmt: skip
    assert (a["delta"], a["r1_id"]) == ("unchanged", "doc:R1:usage/a.mdx#same")
    n = json.loads(con.execute("SELECT attrs FROM node WHERE id = 'doc:R2:usage/spaces.mdx#new'")
                   .fetchone()[0])  # fmt: skip
    assert (n["delta"], n["r1_id"]) == ("added", None)


def test_render_md_has_a_row_per_kind() -> None:
    kinds = {
        k: {"unchanged": 1, "changed": 2, "added": 3, "removed": 4, "top_changed": [],
            "top_added": [], "removed_keys": []}
        for k in delta.KINDS
    }  # fmt: skip
    git = {"summary": "1 file changed", "status_counts": {"M": 1}, "deleted": [], "renamed": [],
           "top_churn": [], "paths_in_pathspec": 1}  # fmt: skip
    md = delta.render_md({"from": "R1", "to": "R2", "kinds": kinds, "git": git})
    assert md.count("| 1 | 2 | 3 | 4 |") == len(delta.KINDS)
    assert "| total | 7 | 14 | 21 | 28 |" in md
