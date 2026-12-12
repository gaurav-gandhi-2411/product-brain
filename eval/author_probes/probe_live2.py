"""Second wave of live scenarios, aimed at lifecycle cases a share/visibility crawl skips.

Usage: probe_live2.py r1|r2 (the questions use r1). Every scenario creates its own users and
memos, so it can be re-run on the same containers. Output: observations_<rel>_wave2.json.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from common import Recorder, ensure_user
from probe_live import Env, vis_of

HERE = Path(__file__).parent


def count(key: str) -> Any:
    return lambda b: {"count": len(b.get(key, []))}


def react(e: Env, who: str, memo: str, kind: str = "HEART") -> tuple[int, Any]:
    body: dict[str, Any] = {"name": memo, "reaction": {"reactionType": kind}}
    if e.rel == "r1":
        body["reaction"]["contentId"] = memo
    return e.go(
        f"react-{who}-{kind}",
        who,
        "POST",
        f"/api/v1/{memo}/reactions",
        body,
        show=lambda b: {"name": b.get("name"), "type": b.get("reactionType")},
    )


def s_sessions(e: Env) -> None:
    """W01: what an already-issued token can still do after archive, password change, sign-out."""
    erin = ensure_user(e.base, e.admin, "erin", "USER")
    e.actors["erin"] = erin
    old = erin.token
    m = e.memo("W01 erin check", "PUBLIC")
    e.go("W01-erin-token-before", "erin", "GET", "/api/v1/auth/me", show=lambda b: {"ok": True})
    e.go(
        "W01-admin-archive-erin",
        "admin",
        "PATCH",
        "/api/v1/users/erin?updateMask=state",
        {"state": "ARCHIVED"},
        show=lambda b: {"state": b.get("state")},
    )
    e.go("W01-erin-old-token-me", "erin", "GET", "/api/v1/auth/me", show=lambda b: {"ok": True})
    e.go(
        "W01-erin-old-token-post",
        "erin",
        "POST",
        "/api/v1/memos",
        {"content": "W01 posted while archived", "visibility": "PUBLIC"},
        show=vis_of,
    )
    e.go(
        "W01-erin-old-token-list",
        "erin",
        "GET",
        "/api/v1/memos?pageSize=5",
        show=count("memos"),
    )
    e.go(
        "W01-admin-restore-erin",
        "admin",
        "PATCH",
        "/api/v1/users/erin?updateMask=state",
        {"state": "NORMAL"},
        show=lambda b: {"state": b.get("state")},
    )
    e.go("W01-erin-token-after-restore", "erin", "GET", "/api/v1/auth/me", show=lambda b: {"ok": 1})
    e.go(
        "W01-admin-change-erin-password",
        "admin",
        "PATCH",
        "/api/v1/users/erin?updateMask=password",
        {"password": "pbq-local-test-pw-2"},
        show=lambda b: {"ok": True},
    )
    e.go("W01-erin-token-after-pw", "erin", "GET", "/api/v1/auth/me", show=lambda b: {"ok": True})
    st, body, _ = e.anon.call(
        "POST",
        "/api/v1/auth/signin",
        {"passwordCredentials": {"username": "erin", "password": "pbq-local-test-pw-1"}},
    )
    e.R.rec("W01-signin-old-password", e.mode, "anon", "POST", "/api/v1/auth/signin", st, body)
    st, body, _ = e.anon.call(
        "POST",
        "/api/v1/auth/signin",
        {"passwordCredentials": {"username": "erin", "password": "pbq-local-test-pw-2"}},
    )
    e.R.rec("W01-signin-new-password", e.mode, "anon", "POST", "/api/v1/auth/signin", st, "ok")
    e.go("W01-erin-signout", "erin", "POST", "/api/v1/auth/signout", {})
    e.go("W01-erin-token-after-signout", "erin", "GET", "/api/v1/auth/me", show=lambda b: {"ok": 1})
    e.R.rec("W01-note", e.mode, "-", "-", "token held", 0, {"same_token": old == erin.token})
    del m


def s_delete_user(e: Env) -> None:
    """W02: admin deletes a user who owns memos, a share, a file, a comment and a reaction."""
    gina = ensure_user(e.base, e.admin, "gina", "USER")
    e.actors["gina"] = gina
    a_pub = e.memo("W02 alice public host", "PUBLIC")

    def gmemo(text: str, vis: str) -> str:
        _, b, _ = gina.call("POST", "/api/v1/memos", {"content": text, "visibility": vis})
        return str(b["name"])

    g_pub, g_prot, g_priv = (
        gmemo("W02 gina public", "PUBLIC"),
        gmemo("W02 gina protected", "PROTECTED"),
        gmemo("W02 gina private", "PRIVATE"),
    )
    from common import MASK

    _, b, _ = gina.call("POST", f"/api/v1/{g_priv}/shares", {})
    tok = str(b["name"]).split("/")[-1]
    MASK.register(tok, "gina-tok")
    import base64

    _st, att, _ = gina.call(
        "POST",
        "/api/v1/attachments",
        {
            "filename": "g.txt",
            "type": "text/plain",
            "content": base64.b64encode(b"gina file").decode(),
        },
    )
    gina.call(
        "PATCH",
        f"/api/v1/{g_pub}/attachments",
        {"name": g_pub, "attachments": [{"name": att["name"]}]},
    )
    aid = att["name"].split("/")[-1]
    _, cm, _ = gina.call(
        "POST", f"/api/v1/{a_pub}/comments", {"content": "W02 gina comment on alice"}
    )
    cname = str(cm["name"])
    react(e, "gina", a_pub)
    e.go("W02-before-share", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=vis_of)
    e.go("W02-before-file", "anon", "GET", f"/file/attachments/{aid}/g.txt", show=lambda b: 1)
    e.go(
        "W02-before-alice-memo-reactions",
        "anon",
        "GET",
        f"/api/v1/{a_pub}",
        show=lambda b: {"reactions": len(b.get("reactions", []))},
    )
    e.go("W02-admin-delete-gina", "admin", "DELETE", "/api/v1/users/gina")
    e.go("W02-anon-gina-public", "anon", "GET", f"/api/v1/{g_pub}", show=vis_of)
    e.go("W02-bob-gina-protected", "bob", "GET", f"/api/v1/{g_prot}", show=vis_of)
    e.go("W02-admin-gina-private", "admin", "GET", f"/api/v1/{g_priv}", show=vis_of)
    e.go("W02-share-after", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=vis_of)
    e.go("W02-file-after", "anon", "GET", f"/file/attachments/{aid}/g.txt", show=lambda b: 1)
    e.go("W02-gina-comment-direct", "anon", "GET", f"/api/v1/{cname}", show=vis_of)
    e.go(
        "W02-alice-comments",
        "alice",
        "GET",
        f"/api/v1/{a_pub}/comments",
        show=count("memos"),
    )
    e.go(
        "W02-alice-memo-reactions-after",
        "anon",
        "GET",
        f"/api/v1/{a_pub}",
        show=lambda b: {"reactions": len(b.get("reactions", []))},
    )
    e.go("W02-gina-token", "gina", "GET", "/api/v1/auth/me", show=lambda b: {"ok": True})
    e.go("W02-gina-profile", "bob", "GET", "/api/v1/users/gina", show=lambda b: {"ok": True})


def s_reactions(e: Env) -> None:
    """W03: who sees reactions, duplicates, who removes them."""
    pub = e.memo("W03 pub", "PUBLIC")
    prot = e.memo("W03 prot", "PROTECTED")
    priv = e.memo("W03 priv", "PRIVATE")
    react(e, "bob", pub)
    react(e, "bob", pub)
    react(e, "carol", pub, "THUMBS_UP")
    react(e, "bob", prot)
    react(e, "bob", priv)
    react(e, "anon", pub)
    rshow = lambda b: {
        "n": len(b.get("reactions", [])),
        "types": [r["reactionType"] for r in b.get("reactions", [])],
    }
    for who in ("anon", "bob", "alice"):
        e.go(f"W03-view-pub-{who}", who, "GET", f"/api/v1/{pub}", show=rshow)
    e.go(
        "W03-list-reactions-pub-anon",
        "anon",
        "GET",
        f"/api/v1/{pub}/reactions",
        show=count("reactions"),
    )
    e.go("W03-view-prot-carol", "carol", "GET", f"/api/v1/{prot}", show=rshow)
    tok = e.share(priv)
    _, _b, _ = e.alice.call(
        "POST",
        f"/api/v1/{priv}/reactions",
        {"name": priv, "reaction": {"contentId": priv, "reactionType": "HEART"}},
    )
    e.go("W03-view-priv-via-share", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=rshow)
    # removal by role
    _, rs, _ = e.bob.call("GET", f"/api/v1/{pub}/reactions")
    names = (
        [r["name"] for r in rs.get("reactions", []) if r.get("creator") == "users/bob"]
        if isinstance(rs, dict)
        else []
    )
    e.R.rec("W03-bob-reaction-names", e.mode, "bob", "GET", "reactions", 200, {"n": len(names)})
    if names:
        e.go("W03-carol-delete-bobs", "carol", "DELETE", f"/api/v1/{names[0]}")
        e.go("W03-anon-delete-bobs", "anon", "DELETE", f"/api/v1/{names[0]}")
        e.go("W03-owner-delete-bobs", "alice", "DELETE", f"/api/v1/{names[0]}")
        e.go("W03-bob-delete-own", "bob", "DELETE", f"/api/v1/{names[0]}")
        e.go("W03-bob-delete-own-again", "bob", "DELETE", f"/api/v1/{names[0]}")
        e.go("W03-after-own-delete", "anon", "GET", f"/api/v1/{pub}", show=rshow)
        _st, _ = react(e, "bob", pub, "THUMBS_UP")
        _, rs2, _ = e.bob.call("GET", f"/api/v1/{pub}/reactions")
        n2 = [r["name"] for r in rs2.get("reactions", []) if r.get("creator") == "users/bob"]
        e.go("W03-admin-delete-bobs", "admin", "DELETE", f"/api/v1/{n2[0]}")
    e.go("W03-after", "anon", "GET", f"/api/v1/{pub}", show=rshow)


def s_edit_delete(e: Env) -> None:
    """W04: edit a shared memo, then delete it with a comment, file, share and relation."""
    memo = e.memo("W04 original text", "PRIVATE")
    aid = e.attach(memo, "W04 file")
    tok = e.share(memo)
    _, cm, _ = e.bob.call("POST", f"/api/v1/{memo}/comments", {"content": "bob cant"})
    host = e.memo("W04 public host", "PUBLIC")
    _, c2, _ = e.bob.call("POST", f"/api/v1/{host}/comments", {"content": "W04 bob comment"})
    e.go(
        "W04-edit-content",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=content",
        {"content": "W04 edited text"},
        show=lambda b: {"content": b.get("content")},
    )
    e.go(
        "W04-link-shows-edit",
        "anon",
        "GET",
        f"/api/v1/shares/{tok}/memo",
        show=lambda b: {"content": b.get("content"), "atts": len(b.get("attachments", []))},
    )
    e.go(
        "W04-admin-edit",
        "admin",
        "PATCH",
        f"/api/v1/{memo}?updateMask=content",
        {"content": "W04 admin edited"},
        show=lambda b: {"content": b.get("content")},
    )
    e.go("W04-delete-host-with-comment", "alice", "DELETE", f"/api/v1/{host}")
    e.go("W04-orphan-comment-direct", "anon", "GET", f"/api/v1/{c2['name']}", show=vis_of)
    e.go("W04-orphan-comment-bob", "bob", "GET", f"/api/v1/{c2['name']}", show=vis_of)
    e.go("W04-delete-memo", "alice", "DELETE", f"/api/v1/{memo}")
    e.go("W04-link-after-delete", "anon", "GET", f"/api/v1/shares/{tok}/memo")
    e.go("W04-file-with-token", "anon", "GET", f"/file/attachments/{aid}/a.txt?share_token={tok}")
    e.go("W04-file-owner", "alice", "GET", f"/file/attachments/{aid}/a.txt")
    e.go("W04-att-meta-owner", "alice", "GET", f"/api/v1/attachments/{aid}", show=lambda b: 1)
    e.go("W04-share-list", "alice", "GET", f"/api/v1/{memo}/shares")
    e.go("W04-delete-again", "alice", "DELETE", f"/api/v1/{memo}")
    del cm


def s_pins_tags(e: Env) -> None:
    """W05: pinned memos and tags per viewer."""
    tag = "#w05tag"
    pr = e.memo(f"W05 private {tag} #w05secret", "PRIVATE")
    pt = e.memo(f"W05 protected {tag}", "PROTECTED")
    pu = e.memo(f"W05 public {tag}", "PUBLIC")
    for m in (pr, pt, pu):
        e.alice.call("PATCH", f"/api/v1/{m}?updateMask=pinned", {"pinned": True})
    pshow = lambda b: {"pinned": b.get("pinned"), "tags": b.get("tags")}
    for who in ("anon", "bob", "alice"):
        e.go(f"W05-view-public-{who}", who, "GET", f"/api/v1/{pu}", show=pshow)
    e.go("W05-bob-view-private", "bob", "GET", f"/api/v1/{pr}", show=pshow)
    for who in ("anon", "bob", "alice", "admin"):
        e.go(
            f"W05-list-pinned-{who}",
            who,
            "GET",
            "/api/v1/memos?pageSize=100&filter=pinned%20%3D%3D%20true",
            show=lambda b: {
                "vis": sorted(m["visibility"] for m in b.get("memos", []) if "W05" in m["content"])
            },
        )
    for who in ("anon", "bob", "alice", "admin"):
        e.go(
            f"W05-tag-secret-{who}",
            who,
            "GET",
            "/api/v1/memos?filter=" + "tag%20in%20%5B%22w05secret%22%5D",
            show=count("memos"),
        )
        e.go(
            f"W05-tag-shared-{who}",
            who,
            "GET",
            "/api/v1/memos?filter=" + "tag%20in%20%5B%22w05tag%22%5D",
            show=lambda b: {"vis": sorted(m["visibility"] for m in b.get("memos", []))},
        )
        st, body, _ = e.actors[who].call("GET", "/api/v1/users/alice:getStats")
        tags = body.get("tagCount", {}) if isinstance(body, dict) else {}
        e.R.rec(
            f"W05-stats-tags-{who}",
            e.mode,
            who,
            "GET",
            "/api/v1/users/alice:getStats",
            st,
            {k: v for k, v in tags.items() if k.startswith("w05")} if st == 200 else body,
        )
        st, body, _ = e.actors[who].call("GET", "/api/v1/users/alice:getStats")
        if st == 200:
            e.R.rec(
                f"W05-stats-pinned-{who}",
                e.mode,
                who,
                "GET",
                "stats",
                st,
                {
                    "pinned": [p for p in body.get("pinnedMemos", [])][:3]
                    if "pinnedMemos" in body
                    else "n/a"
                },
            )


def s_relations(e: Env) -> None:
    """W06: relations to a private memo, and what a share token or a stranger sees of them."""
    priv = e.memo("W06 secret target text SECRETSNIPPET", "PRIVATE")
    pub2 = e.memo("W06 public other", "PUBLIC")
    host = e.memo("W06 public host", "PUBLIC")
    rel = lambda t: {"memo": {"name": host}, "relatedMemo": {"name": t}, "type": "REFERENCE"}
    e.go(
        "W06-alice-set-relations",
        "alice",
        "PATCH",
        f"/api/v1/{host}/relations",
        {"name": host, "relations": [rel(priv), rel(pub2)]},
    )
    rshow = lambda b: {
        "relations": [
            (r["relatedMemo"]["name"][-4:], (r["relatedMemo"].get("snippet") or "")[:30])
            for r in b.get("relations", [])
        ]
    }
    for who in ("anon", "bob", "alice"):
        e.go(f"W06-host-{who}", who, "GET", f"/api/v1/{host}", show=rshow)
        e.go(
            f"W06-list-relations-{who}",
            who,
            "GET",
            f"/api/v1/{host}/relations",
            show=lambda b: [
                (r["relatedMemo"]["name"][-4:], (r["relatedMemo"].get("snippet") or "")[:30])
                for r in b.get("relations", [])
            ],
        )
    tok = e.share(host)
    e.go("W06-via-share", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=rshow)
    e.go(
        "W06-bob-sets-on-alices",
        "bob",
        "PATCH",
        f"/api/v1/{host}/relations",
        {"name": host, "relations": []},
    )
    # bob builds his own memo pointing at alice's private memo
    _, bm, _ = e.bob.call(
        "POST", "/api/v1/memos", {"content": "W06 bob host", "visibility": "PUBLIC"}
    )
    bhost = bm["name"]
    e.go(
        "W06-bob-relates-to-alices-private",
        "bob",
        "PATCH",
        f"/api/v1/{bhost}/relations",
        {
            "name": bhost,
            "relations": [
                {"memo": {"name": bhost}, "relatedMemo": {"name": priv}, "type": "REFERENCE"}
            ],
        },
    )
    e.go("W06-bob-reads-own-host", "bob", "GET", f"/api/v1/{bhost}", show=rshow)
    e.go("W06-alice-reads-bobs-host", "alice", "GET", f"/api/v1/{bhost}", show=rshow)
    e.go(
        "W06-bob-list-own-relations",
        "bob",
        "GET",
        f"/api/v1/{bhost}/relations",
        show=lambda b: [
            (r["relatedMemo"]["name"][-4:], (r["relatedMemo"].get("snippet") or "")[:30])
            for r in b.get("relations", [])
        ],
    )
    e.go(
        "W06-alice-list-backlinks-of-private",
        "alice",
        "GET",
        f"/api/v1/{priv}/relations",
        show=lambda b: [
            (r["memo"]["name"][-4:], (r["memo"].get("snippet") or "")[:30])
            for r in b.get("relations", [])
        ],
    )
    e.go("W06-anon-reads-bobs-host", "anon", "GET", f"/api/v1/{bhost}", show=rshow)
    ghost = {"memo": {"name": bhost}, "relatedMemo": {"name": "memos/zzzzzzzzzzzzzzzzzzzzzz"}}
    e.go(
        "W06-bob-relates-to-nonexistent",
        "bob",
        "PATCH",
        f"/api/v1/{bhost}/relations",
        {"name": bhost, "relations": [{**ghost, "type": "REFERENCE"}]},
    )
    e.go("W06-alice-delete-priv", "alice", "DELETE", f"/api/v1/{priv}")
    e.go("W06-host-after-delete", "anon", "GET", f"/api/v1/{host}", show=rshow)


def json_trim(b: Any) -> Any:
    import json

    return json.dumps(b)[:150]


def s_attachments(e: Env) -> None:
    """W07: cross-user attachment linking, attachment records, deletion by role."""
    import base64

    _, att, _ = e.alice.call(
        "POST",
        "/api/v1/attachments",
        {
            "filename": "x.txt",
            "type": "text/plain",
            "content": base64.b64encode(b"alice unlinked").decode(),
        },
    )
    aname = att["name"]
    aid = aname.split("/")[-1]
    e.go(
        "W07-bob-reads-alices-unlinked",
        "bob",
        "GET",
        f"/file/attachments/{aid}/x.txt",
        show=lambda b: 1,
    )
    _, bm, _ = e.bob.call(
        "POST", "/api/v1/memos", {"content": "W07 bob host", "visibility": "PUBLIC"}
    )
    bm_name = bm["name"]
    e.go(
        "W07-bob-attaches-alices-file",
        "bob",
        "PATCH",
        f"/api/v1/{bm_name}/attachments",
        {"name": bm_name, "attachments": [{"name": aname}]},
        show=lambda b: {"ok": True},
    )
    e.go(
        "W07-anon-reads-via-bobs-memo",
        "anon",
        "GET",
        f"/file/attachments/{aid}/x.txt",
        show=lambda b: {"body": str(b)[:20]},
    )
    e.go(
        "W07-alice-still-reads",
        "alice",
        "GET",
        f"/file/attachments/{aid}/x.txt",
        show=lambda b: {"body": str(b)[:20]},
    )
    m = e.memo("W07 private with file", "PRIVATE")
    pid = e.attach(m, "private file text")
    for who in ("anon", "bob", "admin", "alice"):
        e.go(
            f"W07-meta-{who}",
            who,
            "GET",
            f"/api/v1/attachments/{pid}",
            show=lambda b: {"filename": b.get("filename")},
        )
        e.go(
            f"W07-file-{who}",
            who,
            "GET",
            f"/file/attachments/{pid}/a.txt",
            show=lambda b: {"body": str(b)[:20]},
        )
    e.go("W07-list-bob", "bob", "GET", "/api/v1/attachments?pageSize=50", show=count("attachments"))
    e.go("W07-delete-bob", "bob", "DELETE", f"/api/v1/attachments/{pid}")
    e.go("W07-delete-admin", "admin", "DELETE", f"/api/v1/attachments/{pid}")
    e.go(
        "W07-file-after-others-delete",
        "alice",
        "GET",
        f"/file/attachments/{pid}/a.txt",
        show=lambda b: {"body": str(b)[:20]},
    )
    e.go("W07-delete-owner", "alice", "DELETE", f"/api/v1/attachments/{pid}")
    e.go("W07-file-after-owner-delete", "alice", "GET", f"/file/attachments/{pid}/a.txt")
    e.go(
        "W07-memo-after",
        "alice",
        "GET",
        f"/api/v1/{m}",
        show=lambda b: {"atts": len(b.get("attachments", []))},
    )


def s_archived_views(e: Env) -> None:
    """W08: an archived public memo as seen by each role, in lists and search."""
    memo = e.memo("W08 archived probe #w08tag", "PUBLIC")
    other = e.memo("W08 active probe #w08tag", "PUBLIC")
    e.go(
        "W08-archive",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=state",
        {"state": "ARCHIVED"},
        show=lambda b: {"state": b.get("state")},
    )
    for who in ("anon", "bob", "admin", "alice"):
        e.go(f"W08-direct-{who}", who, "GET", f"/api/v1/{memo}", show=vis_of)
    q = "tag%20in%20%5B%22w08tag%22%5D"
    for who in ("anon", "bob", "admin", "alice"):
        e.go(
            f"W08-list-default-{who}",
            who,
            "GET",
            f"/api/v1/memos?filter={q}",
            show=lambda b: {"states": sorted(m["state"] for m in b.get("memos", []))},
        )
        e.go(
            f"W08-list-archived-{who}",
            who,
            "GET",
            f"/api/v1/memos?state=ARCHIVED&filter={q}",
            show=lambda b: {"states": sorted(m["state"] for m in b.get("memos", []))},
        )
    e.go(
        "W08-bob-comment",
        "bob",
        "POST",
        f"/api/v1/{memo}/comments",
        {"content": "late comment"},
        show=vis_of,
    )
    e.go("W08-comments-anon", "anon", "GET", f"/api/v1/{memo}/comments", show=count("memos"))
    e.go(
        "W08-edit-archived",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=content",
        {"content": "W08 edited while archived #w08tag"},
        show=vis_of,
    )
    e.go(
        "W08-visibility-flip-archived",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=visibility",
        {"visibility": "PRIVATE"},
        show=vis_of,
    )
    e.go("W08-bob-after-flip", "bob", "GET", f"/api/v1/{memo}", show=vis_of)
    del other


def s_comment_parent(e: Env) -> None:
    """W09: a comment keeps its own visibility when the parent flips; link on a comment."""
    parent = e.memo("W09 parent", "PUBLIC")
    _, c, _ = e.bob.call(
        "POST", f"/api/v1/{parent}/comments", {"content": "W09 bob public comment"}
    )
    cname = c["name"]
    e.go("W09-comment-visibility", "bob", "GET", f"/api/v1/{cname}", show=vis_of)
    tok = e.share(parent)
    _, bc, _ = e.bob.call("POST", f"/api/v1/{cname}/shares", {})
    ctok = str(bc.get("name", "")).split("/")[-1] if isinstance(bc, dict) else ""
    if ctok:
        from common import MASK

        MASK.register(ctok, "comment-tok")
    e.go(
        "W09-parent-to-private",
        "alice",
        "PATCH",
        f"/api/v1/{parent}?updateMask=visibility",
        {"visibility": "PRIVATE"},
        show=vis_of,
    )
    for who in ("anon", "bob", "alice", "admin"):
        e.go(
            f"W09-comment-direct-{who}",
            who,
            "GET",
            f"/api/v1/{cname}",
            show=lambda b: {"vis": b.get("visibility"), "parent": b.get("parent")},
        )
    e.go("W09-parent-comments-bob", "bob", "GET", f"/api/v1/{parent}/comments", show=count("memos"))
    e.go(
        "W09-parent-comments-alice",
        "alice",
        "GET",
        f"/api/v1/{parent}/comments",
        show=count("memos"),
    )
    e.go("W09-parent-link", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=vis_of)
    if ctok:
        e.go(
            "W09-comment-link",
            "anon",
            "GET",
            f"/api/v1/shares/{ctok}/memo",
            show=lambda b: {"parent": b.get("parent"), "vis": b.get("visibility")},
        )
    e.go(
        "W09-list-all-bob",
        "bob",
        "GET",
        "/api/v1/memos?pageSize=200",
        show=lambda b: {"has_comment": any(m["name"] == cname for m in b.get("memos", []))},
    )


def main() -> None:
    rel = sys.argv[1]
    rec = Recorder(rel)
    for mode in ("pub", "priv"):
        e = Env(rel, mode, rec)
        for fn in (
            s_sessions,
            s_delete_user,
            s_reactions,
            s_edit_delete,
            s_pins_tags,
            s_relations,
            s_attachments,
            s_archived_views,
            s_comment_parent,
        ):
            try:
                fn(e)
            except Exception as exc:  # noqa: BLE001  # keep going; the log shows where it stopped
                rec.rec("ERR", mode, "-", fn.__name__, "-", 0, repr(exc)[:200])
    rec.save(str(HERE / f"observations_{rel}_wave2.json"))


if __name__ == "__main__":
    main()
