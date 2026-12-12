"""Live scenarios for the question set. Usage: probe_live.py r1|r2.

Every scenario creates its own memos, so the script can be re-run on the same containers.
The scenarios that change global state (access mode, user archive) run last and restore it.
Output: masked observations in observations_<release>.json next to this file.
"""

from __future__ import annotations

import base64
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from common import MASK, PORTS, Client, Recorder, ensure_user, sign_in

HERE = Path(__file__).parent


class Env:
    """One container plus the four identities used by every scenario."""

    def __init__(self, rel: str, mode: str, rec: Recorder) -> None:
        self.rel, self.mode, self.R = rel, mode, rec
        self.base = f"http://localhost:{PORTS[(rel, mode)]}"
        self.anon = Client(self.base)
        self.admin = sign_in(self.base, "admin")
        self.alice = sign_in(self.base, "alice")
        self.bob = sign_in(self.base, "bob")
        self.carol = ensure_user(self.base, self.admin, "carol", "USER")
        self.actors = {
            "anon": self.anon,
            "bob": self.bob,
            "carol": self.carol,
            "admin": self.admin,
            "alice": self.alice,
        }

    def memo(self, content: str, vis: str, **extra: Any) -> str:
        _, body, _ = self.alice.call(
            "POST", "/api/v1/memos", {"content": content, "visibility": vis, **extra}
        )
        return str(body["name"])

    def share(self, memo: str, who: str = "alice", expire: str | None = None) -> str:
        payload: dict[str, Any] = {"expireTime": expire} if expire else {}
        status, body, _ = self.actors[who].call("POST", f"/api/v1/{memo}/shares", payload)
        if status != 200:
            raise RuntimeError(f"share failed {status} {body}")
        token = str(body["name"]).split("/")[-1]
        MASK.register(token, f"tok{len(MASK.known)}")
        return token

    def attach(self, memo: str, text: str, fname: str = "a.txt") -> str:
        content = base64.b64encode(text.encode()).decode()
        _, att, _ = self.alice.call(
            "POST",
            "/api/v1/attachments",
            {"filename": fname, "type": "text/plain", "content": content},
        )
        self.alice.call(
            "PATCH",
            f"/api/v1/{memo}/attachments",
            {"name": memo, "attachments": [{"name": att["name"]}]},
        )
        return str(att["name"].split("/")[-1])

    def go(
        self,
        tag: str,
        who: str,
        method: str,
        path: str,
        body: Any = None,
        show: Any = None,
        note: str = "",
    ) -> tuple[int, Any]:
        status, resp, hdrs = self.actors[who].call(method, path, body)
        if not note and "Cache-Control" in hdrs and path.startswith("/file/"):
            note = f"cache-control: {hdrs['Cache-Control']}"
        if status == 200:
            view = show(resp) if show else {"ok": True}
        else:
            view = resp
        self.R.rec(tag, self.mode, who, method, path, status, view, note)
        return status, resp


def vis_of(body: Any) -> Any:
    return {"visibility": body.get("visibility"), "state": body.get("state")}


def s_share_lifecycle(e: Env) -> None:
    """L01 revoke then re-create; L02 expiry; both against a PRIVATE memo."""
    memo = e.memo("L01 revoke test", "PRIVATE")
    tok_a = e.share(memo)
    e.go("L01-old-link-before", "anon", "GET", f"/api/v1/shares/{tok_a}/memo", show=vis_of)
    e.go("L01-delete-share", "alice", "DELETE", f"/api/v1/{memo}/shares/{tok_a}")
    e.go("L01-old-link-after-revoke", "anon", "GET", f"/api/v1/shares/{tok_a}/memo")
    e.go("L01-never-existed-token", "anon", "GET", "/api/v1/shares/zzzzzzzzzzzzzzzzzzzzzz/memo")
    tok_b = e.share(memo)
    e.R.rec(
        "L01-new-token-differs",
        e.mode,
        "alice",
        "POST",
        f"/api/v1/{memo}/shares",
        200,
        {"differs_from_old": tok_a != tok_b},
    )
    e.go("L01-new-link", "anon", "GET", f"/api/v1/shares/{tok_b}/memo", show=vis_of)
    e.go("L01-old-link-after-recreate", "anon", "GET", f"/api/v1/shares/{tok_a}/memo")
    e.go(
        "L01-list-shares",
        "alice",
        "GET",
        f"/api/v1/{memo}/shares",
        show=lambda b: {"count": len(b.get("memoShares", []))},
    )
    e.go("L01-bob-delete-share", "bob", "DELETE", f"/api/v1/{memo}/shares/{tok_b}")
    # expiry
    soon = (datetime.now(UTC) + timedelta(seconds=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    past = (datetime.now(UTC) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    e.go("L02-expire-in-past", "alice", "POST", f"/api/v1/{memo}/shares", {"expireTime": past})
    tok_c = e.share(memo, expire=soon)
    e.go("L02-before-expiry", "anon", "GET", f"/api/v1/shares/{tok_c}/memo", show=vis_of)
    time.sleep(6)
    e.go("L02-after-expiry", "anon", "GET", f"/api/v1/shares/{tok_c}/memo")
    e.go(
        "L02-list-after-expiry",
        "alice",
        "GET",
        f"/api/v1/{memo}/shares",
        show=lambda b: {"count": len(b.get("memoShares", []))},
    )
    e.go("L02-expired-visible-to-owner-memo", "alice", "GET", f"/api/v1/{memo}", show=vis_of)


def s_visibility_flip_and_files(e: Env) -> None:
    """L03 visibility changed twice then the earlier link; L04 attachment URL per role."""
    memo = e.memo("L03 flip", "PRIVATE")
    aid = e.attach(memo, "L03 file body")
    fpath = f"/file/attachments/{aid}/a.txt"
    tok = e.share(memo)
    for step in ("PUBLIC", "PROTECTED", "PRIVATE"):
        e.go(
            f"L03-set-{step}",
            "alice",
            "PATCH",
            f"/api/v1/{memo}?updateMask=visibility",
            {"visibility": step},
            show=vis_of,
        )
        for who in ("anon", "bob", "admin"):
            e.go(f"L04-file-when-{step}", who, "GET", fpath, show=lambda b: {"body": str(b)[:20]})
        e.go(f"L03-link-when-{step}", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=vis_of)
        e.go(
            f"L04-file-with-token-when-{step}",
            "anon",
            "GET",
            f"{fpath}?share_token={tok}",
            show=lambda b: {"body": str(b)[:20]},
        )
    e.go("L04-attachment-meta-when-PRIVATE", "bob", "GET", f"/api/v1/attachments/{aid}")
    e.go("L04-attachment-meta-when-PRIVATE", "anon", "GET", f"/api/v1/attachments/{aid}")
    e.go("L04-delete-share", "alice", "DELETE", f"/api/v1/{memo}/shares/{tok}")
    e.go("L04-file-with-revoked-token", "anon", "GET", f"{fpath}?share_token={tok}")
    # unlinked attachment (never attached) and attachment after memo deletion
    content = base64.b64encode(b"orphan").decode()
    _, att, _ = e.alice.call(
        "POST",
        "/api/v1/attachments",
        {"filename": "o.txt", "type": "text/plain", "content": content},
    )
    oid = att["name"].split("/")[-1]
    for who in ("anon", "bob", "admin", "alice"):
        e.go(
            "L04-unlinked-file",
            who,
            "GET",
            f"/file/attachments/{oid}/o.txt",
            show=lambda b: {"body": str(b)[:20]},
        )
    memo2 = e.memo("L04 delete me", "PUBLIC")
    aid2 = e.attach(memo2, "gone soon", "g.txt")
    e.go(
        "L04-before-delete",
        "anon",
        "GET",
        f"/file/attachments/{aid2}/g.txt",
        show=lambda b: {"body": str(b)[:20]},
    )
    e.go("L04-delete-memo", "alice", "DELETE", f"/api/v1/{memo2}")
    for who in ("anon", "alice", "admin"):
        e.go("L04-file-after-memo-delete", who, "GET", f"/file/attachments/{aid2}/g.txt")


def s_participation(e: Env) -> None:
    """L05 comment and reaction per role and visibility, including the comment's own visibility."""
    for vis in ("PRIVATE", "PROTECTED", "PUBLIC"):
        memo = e.memo(f"L05 {vis}", vis)
        for who in ("anon", "bob", "admin"):
            e.go(
                f"L05-comment-on-{vis}",
                who,
                "POST",
                f"/api/v1/{memo}/comments",
                {"content": f"hi {who}"},
                show=vis_of,
            )
            rbody: dict[str, Any] = {"name": memo, "reaction": {"reactionType": "HEART"}}
            if e.rel == "r1":
                rbody["reaction"]["contentId"] = memo
            e.go(
                f"L05-react-on-{vis}",
                who,
                "POST",
                f"/api/v1/{memo}/reactions",
                rbody,
                show=lambda b: {"creator": b.get("creator")},
            )
        for who in ("anon", "bob", "alice"):
            e.go(
                f"L05-list-comments-on-{vis}",
                who,
                "GET",
                f"/api/v1/{memo}/comments",
                show=lambda b: {"count": len(b.get("memos", []))},
            )
    # an explicit comment visibility on a PUBLIC memo
    memo = e.memo("L05 explicit", "PUBLIC")
    e.go(
        "L05-bob-comment-explicit-PUBLIC",
        "bob",
        "POST",
        f"/api/v1/{memo}/comments",
        {"content": "explicit", "visibility": "PUBLIC"},
        show=vis_of,
    )
    for who in ("anon", "alice"):
        e.go(
            "L05-list-after-explicit",
            who,
            "GET",
            f"/api/v1/{memo}/comments",
            show=lambda b: {"count": len(b.get("memos", []))},
        )
    # share a comment memo
    _, comment, _ = e.alice.call("POST", f"/api/v1/{memo}/comments", {"content": "alice reply"})
    cname = comment["name"]
    status_sh, sh, _ = e.alice.call("POST", f"/api/v1/{cname}/shares", {})
    e.R.rec(
        "L18-share-a-comment",
        e.mode,
        "alice",
        "POST",
        "/api/v1/memos/<comment>/shares",
        status_sh,
        sh if "name" not in sh else {"created": True},
    )
    if "name" in sh:
        tok = sh["name"].split("/")[-1]
        MASK.register(tok, "comment-tok")
        e.go(
            "L18-read-shared-comment",
            "anon",
            "GET",
            f"/api/v1/shares/{tok}/memo",
            show=lambda b: {
                "parent": b.get("parent"),
                "content": b.get("content"),
                "relations": len(b.get("relations", [])),
            },
        )


def s_admin_actions(e: Env) -> None:
    """L06 what an instance admin can do to another user's PRIVATE memo."""
    memo = e.memo("L06 private", "PRIVATE")
    e.go("L06-admin-read", "admin", "GET", f"/api/v1/{memo}", show=vis_of)
    e.go(
        "L06-admin-edit",
        "admin",
        "PATCH",
        f"/api/v1/{memo}?updateMask=content",
        {"content": "edited by admin"},
        show=lambda b: {"content": b.get("content")},
    )
    e.go(
        "L06-admin-create-share",
        "admin",
        "POST",
        f"/api/v1/{memo}/shares",
        {},
        show=lambda b: {"created": True},
    )
    e.go(
        "L06-admin-list-shares",
        "admin",
        "GET",
        f"/api/v1/{memo}/shares",
        show=lambda b: {"count": len(b.get("memoShares", []))},
    )
    e.go(
        "L06-admin-set-visibility",
        "admin",
        "PATCH",
        f"/api/v1/{memo}?updateMask=visibility",
        {"visibility": "PROTECTED"},
        show=vis_of,
    )
    e.go(
        "L06-admin-in-list",
        "admin",
        "GET",
        "/api/v1/memos?pageSize=100",
        show=lambda b: {"sees_L06": any(m["name"] == memo for m in b.get("memos", []))},
    )
    e.go(
        "L06-alice-after",
        "alice",
        "GET",
        f"/api/v1/{memo}",
        show=lambda b: {"content": b.get("content"), "visibility": b.get("visibility")},
    )
    # reaction removal
    rm = e.memo("L06 reaction target", "PROTECTED")
    rbody: dict[str, Any] = {"name": rm, "reaction": {"reactionType": "HEART"}}
    if e.rel == "r1":
        rbody["reaction"]["contentId"] = rm
    _, r = e.go(
        "L06-bob-react",
        "bob",
        "POST",
        f"/api/v1/{rm}/reactions",
        rbody,
        show=lambda b: {"creator": b.get("creator")},
    )
    rname = r["name"]
    e.go("L06-memo-owner-delete-bobs-reaction", "alice", "DELETE", f"/api/v1/{rname}")
    e.go("L06-admin-delete-bobs-reaction", "admin", "DELETE", f"/api/v1/{rname}")
    # delete
    dm = e.memo("L06 delete target", "PRIVATE")
    e.go("L06-admin-delete-memo", "admin", "DELETE", f"/api/v1/{dm}")
    e.go("L06-alice-reads-deleted", "alice", "GET", f"/api/v1/{dm}")
    # R1 split: comment on someone else's private memo
    pm = e.memo("L06 comment target", "PRIVATE")
    e.go(
        "L06-admin-comment-on-private",
        "admin",
        "POST",
        f"/api/v1/{pm}/comments",
        {"content": "admin was here"},
        show=vis_of,
    )
    e.go(
        "L06-admin-list-comments-on-private",
        "admin",
        "GET",
        f"/api/v1/{pm}/comments",
        show=lambda b: {"count": len(b.get("memos", []))},
    )
    pa = e.attach(pm, "private file")
    e.go(
        "L06-admin-file",
        "admin",
        "GET",
        f"/file/attachments/{pa}/a.txt",
        show=lambda b: {"body": str(b)[:20]},
    )
    e.go(
        "L06-admin-attachment-meta",
        "admin",
        "GET",
        f"/api/v1/attachments/{pa}",
        show=lambda b: {"filename": b.get("filename")},
    )


def s_filters_stats(e: Env) -> None:
    """L07 filters and stats cannot widen what a reader sees; archived state."""
    tag = f"#l07{e.rel}{e.mode}"
    pm = e.memo(f"secret {tag}", "PRIVATE")
    e.memo(f"protected {tag}", "PROTECTED")
    e.memo(f"public {tag}", "PUBLIC")
    needle = f'content.contains("{tag}")'
    for who in ("anon", "bob", "alice"):
        e.go(
            "L07-search-all",
            who,
            "GET",
            f"/api/v1/memos?pageSize=50&filter={quote(needle)}",
            show=lambda b: sorted(m["visibility"] for m in b.get("memos", [])),
        )
    e.go(
        "L07-filter-private-as-bob",
        "bob",
        "GET",
        "/api/v1/memos?filter=" + quote('visibility == "PRIVATE"'),
        show=lambda b: {"count": len(b.get("memos", []))},
    )
    e.go(
        "L07-filter-creator-private-as-bob",
        "bob",
        "GET",
        "/api/v1/memos?filter=" + quote(f'creator == "users/alice" && {needle}'),
        show=lambda b: sorted(m["visibility"] for m in b.get("memos", [])),
    )
    for who in ("anon", "bob", "alice"):
        e.go(
            "L07-stats",
            who,
            "GET",
            "/api/v1/users/alice:getStats",
            show=lambda b: {
                "total": b.get("totalMemoCount"),
                "tags_has_l07": any("l07" in t for t in (b.get("tagCount") or {})),
            },
        )
    e.go(
        "L07-archive-own",
        "alice",
        "PATCH",
        f"/api/v1/{pm}?updateMask=state",
        {"state": "ARCHIVED"},
        show=lambda b: {"state": b.get("state")},
    )
    e.go(
        "L07-archived-listing-as-bob",
        "bob",
        "GET",
        "/api/v1/memos?state=ARCHIVED",
        show=lambda b: {"count": len(b.get("memos", []))},
    )


def s_archive_share(e: Env) -> None:
    """L08 archive a shared PUBLIC memo and restore it."""
    memo = e.memo("L08 archive", "PUBLIC")
    tok = e.share(memo)
    e.go(
        "L08-archive",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=state",
        {"state": "ARCHIVED"},
        show=lambda b: {"state": b.get("state")},
    )
    for who in ("anon", "bob", "admin", "alice"):
        e.go("L08-read-archived", who, "GET", f"/api/v1/{memo}", show=vis_of)
    e.go("L08-link-while-archived", "anon", "GET", f"/api/v1/shares/{tok}/memo")
    e.go(
        "L08-share-archived-new",
        "alice",
        "POST",
        f"/api/v1/{memo}/shares",
        {},
        show=lambda b: {"created": True},
    )
    e.go(
        "L08-restore",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=state",
        {"state": "NORMAL"},
        show=lambda b: {"state": b.get("state")},
    )
    e.go("L08-link-after-restore", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=vis_of)
    e.go("L08-delete-then-link", "alice", "DELETE", f"/api/v1/{memo}")
    e.go("L08-link-after-delete", "anon", "GET", f"/api/v1/shares/{tok}/memo")


def s_spaces(e: Env) -> None:
    """L12/L13 (R2 only) space membership lifecycle for SPACE memos and files."""
    sid = f"pbq{int(time.time())}"
    sp = f"spaces/{sid}"
    e.go(
        "L12-create-space",
        "alice",
        "POST",
        f"/api/v1/spaces?spaceId={sid}",
        {"title": "pbq"},
        show=lambda b: {"role": b.get("currentUserRole")},
    )
    _, inv = e.go(
        "L12-invite-bob",
        "alice",
        "POST",
        f"/api/v1/{sp}/invitations",
        {"invitee": "users/bob", "role": "USER"},
        show=lambda b: {"name": b["name"]},
    )
    e.go(
        "L12-bob-places-memo-before-accepting",
        "bob",
        "POST",
        "/api/v1/memos",
        {"content": "x", "visibility": "PROTECTED", "space": sp},
    )
    e.go(
        "L12-bob-accepts",
        "bob",
        "POST",
        f"/api/v1/{inv['name']}:accept",
        {},
        show=lambda b: {"role": b.get("role")},
    )
    memo = e.memo("L12 space memo", "SPACE", space=sp)
    aid = e.attach(memo, "space body", "s.txt")
    for who in ("anon", "bob", "carol", "admin"):
        e.go("L12-read-space-memo", who, "GET", f"/api/v1/{memo}", show=vis_of)
        e.go(
            "L12-file-space-memo",
            who,
            "GET",
            f"/file/attachments/{aid}/s.txt",
            show=lambda b: {"body": str(b)[:20]},
        )
    e.go("L12-share-space-memo", "alice", "POST", f"/api/v1/{memo}/shares", {})
    prot = e.memo("L13 protected in space", "PROTECTED", space=sp)
    e.go(
        "L13-carol-reads-assigned-protected",
        "carol",
        "GET",
        f"/api/v1/{prot}",
        show=lambda b: {"visibility": b.get("visibility"), "space_field": b.get("space")},
    )
    e.go(
        "L13-bob-reads-assigned-protected",
        "bob",
        "GET",
        f"/api/v1/{prot}",
        show=lambda b: {"visibility": b.get("visibility"), "space_field": b.get("space")},
    )
    priv = e.memo("L13 private in space", "PRIVATE", space=sp)
    e.go("L13-bob-reads-assigned-private", "bob", "GET", f"/api/v1/{priv}", show=vis_of)
    e.go(
        "L13-bob-list-space",
        "bob",
        "GET",
        "/api/v1/memos?pageSize=50&filter=" + quote(f'space == "{sp}"'),
        show=lambda b: sorted(m["visibility"] for m in b.get("memos", [])),
    )
    e.go(
        "L13-carol-list-space",
        "carol",
        "GET",
        "/api/v1/memos?pageSize=50&filter=" + quote(f'space == "{sp}"'),
        show=lambda b: sorted(m["visibility"] for m in b.get("memos", [])),
    )
    e.go(
        "L13-admin-list-space",
        "admin",
        "GET",
        "/api/v1/memos?pageSize=50&filter=" + quote(f'space == "{sp}"'),
        show=lambda b: sorted(m["visibility"] for m in b.get("memos", [])),
    )
    e.go(
        "L12-bob-comment-on-space-memo-default",
        "bob",
        "POST",
        f"/api/v1/{memo}/comments",
        {"content": "c"},
        show=vis_of,
    )
    e.go("L12-remove-bob", "alice", "DELETE", f"/api/v1/{sp}/members/bob")
    for what, path in (("memo", f"/api/v1/{memo}"), ("file", f"/file/attachments/{aid}/s.txt")):
        e.go(f"L12-former-member-{what}", "bob", "GET", path)
    e.go("L12-former-member-deletes-own-space-memo", "alice", "GET", f"/api/v1/{memo}", show=vis_of)
    # share then SPACE
    sm = e.memo("L12 share first", "PROTECTED", space=sp)
    tok = e.share(sm)
    e.go(
        "L12-switch-to-SPACE-with-share",
        "alice",
        "PATCH",
        f"/api/v1/{sm}?updateMask=visibility",
        {"visibility": "SPACE"},
    )
    e.go("L12-delete-share", "alice", "DELETE", f"/api/v1/{sm}/shares/{tok}")
    e.go(
        "L12-switch-to-SPACE-after-revoke",
        "alice",
        "PATCH",
        f"/api/v1/{sm}?updateMask=visibility",
        {"visibility": "SPACE"},
        show=vis_of,
    )
    # delete space
    e.go("L12-delete-space", "alice", "DELETE", f"/api/v1/{sp}")
    e.go("L12-memo-after-space-delete", "alice", "GET", f"/api/v1/{memo}")
    e.go("L12-file-after-space-delete", "alice", "GET", f"/file/attachments/{aid}/s.txt")
    e.go("L13-protected-assigned-after-space-delete", "alice", "GET", f"/api/v1/{prot}")
    # an author who is the only admin of a space cannot be archived
    sid2 = f"pbq{int(time.time())}b"
    e.go(
        "L14-create-space",
        "alice",
        "POST",
        f"/api/v1/spaces?spaceId={sid2}",
        {"title": "pbq2"},
        show=lambda b: {"role": b.get("currentUserRole")},
    )
    e.go(
        "L14-archive-sole-admin",
        "admin",
        "PATCH",
        "/api/v1/users/alice?updateMask=state",
        {"state": "ARCHIVED"},
    )
    e.go("L14-delete-space", "alice", "DELETE", f"/api/v1/spaces/{sid2}")
    # a throwaway user with a membership cannot be deleted, even with force
    dave = ensure_user(e.base, e.admin, "dave", "USER")
    e.actors["dave"] = dave
    sid3 = f"pbq{int(time.time())}c"
    e.go(
        "L14-dave-creates-space",
        "dave",
        "POST",
        f"/api/v1/spaces?spaceId={sid3}",
        {"title": "pbq3"},
        show=lambda b: {"role": b.get("currentUserRole")},
    )
    e.go("L14-delete-user-with-membership", "admin", "DELETE", "/api/v1/users/dave?force=true")
    e.go("L14-delete-dave-space", "dave", "DELETE", f"/api/v1/spaces/{sid3}")


def s_global_state(e: Env) -> None:
    """L10 access mode flip (R2), L11 archived author; restores both."""
    memo = e.memo("L10 public memo", "PUBLIC")
    tok = e.share(memo)
    aid = e.attach(memo, "L10 file")
    fpath = f"/file/attachments/{aid}/a.txt"
    e.go(
        "L10-profile",
        "anon",
        "GET",
        "/api/v1/instance/profile",
        show=lambda b: {"accessMode": b.get("accessMode"), "instanceUrl": b.get("instanceUrl")},
    )
    s, b, _ = e.admin.call("GET", "/api/v1/instance/settings/ACCESS")
    e.R.rec(
        "L10-get-ACCESS-setting", e.mode, "admin", "GET", "/api/v1/instance/settings/ACCESS", s, b
    )
    if e.rel == "r2":
        flip = "INSTANCE_ACCESS_MODE_PRIVATE" if e.mode == "pub" else "INSTANCE_ACCESS_MODE_PUBLIC"
        orig = "INSTANCE_ACCESS_MODE_PUBLIC" if e.mode == "pub" else "INSTANCE_ACCESS_MODE_PRIVATE"
        e.go(
            "L10-flip-access",
            "admin",
            "PATCH",
            "/api/v1/instance/settings/ACCESS",
            {"name": "instance/settings/ACCESS", "accessSetting": {"accessMode": flip}},
            show=lambda b: b,
        )
        for who in ("anon", "bob"):
            e.go("L10-read-public-after-flip", who, "GET", f"/api/v1/{memo}", show=vis_of)
        e.go("L10-link-after-flip", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=vis_of)
        e.go("L10-file-after-flip", "anon", "GET", fpath, show=lambda b: {"body": str(b)[:20]})
        e.go(
            "L10-file-token-after-flip",
            "anon",
            "GET",
            f"{fpath}?share_token={tok}",
            show=lambda b: {"body": str(b)[:20]},
        )
        e.go(
            "L10-profile-after-flip",
            "anon",
            "GET",
            "/api/v1/instance/profile",
            show=lambda b: {"accessMode": b.get("accessMode")},
        )
        e.go("L10-rss-after-flip", "anon", "GET", "/explore/rss.xml", show=lambda b: str(b)[:40])
        e.go(
            "L10-restore-access",
            "admin",
            "PATCH",
            "/api/v1/instance/settings/ACCESS",
            {"name": "instance/settings/ACCESS", "accessSetting": {"accessMode": orig}},
            show=lambda b: b,
        )
        e.go("L10-read-after-restore", "anon", "GET", f"/api/v1/{memo}", show=vis_of)
    # archive the author
    e.go(
        "L11-archive-alice",
        "admin",
        "PATCH",
        "/api/v1/users/alice?updateMask=state",
        {"state": "ARCHIVED"},
        show=lambda b: {"state": b.get("state")},
    )
    s, b, _ = Client(e.base).call(
        "POST",
        "/api/v1/auth/signin",
        {"passwordCredentials": {"username": "alice", "password": "pbq-local-test-pw-1"}},
    )
    e.R.rec(
        "L11-archived-alice-signin",
        e.mode,
        "alice",
        "POST",
        "/api/v1/auth/signin",
        s,
        b if s != 200 else {"ok": True},
    )
    e.go("L11-public-memo-of-archived-author", "anon", "GET", f"/api/v1/{memo}", show=vis_of)
    e.go("L11-link-of-archived-author", "anon", "GET", f"/api/v1/shares/{tok}/memo", show=vis_of)
    e.go("L11-file-of-archived-author", "anon", "GET", fpath, show=lambda b: {"body": str(b)[:20]})
    e.go(
        "L11-restore-alice",
        "admin",
        "PATCH",
        "/api/v1/users/alice?updateMask=state",
        {"state": "NORMAL"},
        show=lambda b: {"state": b.get("state")},
    )
    e.go("L11-public-memo-after-restore", "anon", "GET", f"/api/v1/{memo}", show=vis_of)


def main() -> None:
    rel = sys.argv[1]
    rec = Recorder(rel)
    for mode in ("pub", "priv"):
        env = Env(rel, mode, rec)
        for fn in (
            s_share_lifecycle,
            s_visibility_flip_and_files,
            s_participation,
            s_admin_actions,
            s_filters_stats,
            s_archive_share,
        ):
            fn(env)
        if rel == "r2" and mode == "pub":
            s_spaces(env)
        s_global_state(env)
    rec.save(str(HERE / f"observations_{rel}.json"))


if __name__ == "__main__":
    main()
