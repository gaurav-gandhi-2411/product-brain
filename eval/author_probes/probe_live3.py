"""Third wave of live scenarios (R1): outcomes that hinge on error paths and limits.

Usage: probe_live3.py r1. Output: observations_<rel>_wave3.json. Fresh pbq-r1-* containers.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Any

from common import MASK, Recorder
from probe_live import Env, vis_of

HERE = Path(__file__).parent


def vf(b: Any) -> dict[str, Any]:
    return {
        "content": str(b.get("content", ""))[:40],
        "vis": b.get("visibility"),
        "pinned": b.get("pinned"),
        "state": b.get("state"),
        "creator": b.get("creator"),
    }


def s_update_rules(e: Env) -> None:
    """X: who can change what on a memo, and the exact refusals for bad update requests."""
    m = e.memo("X1 original", "PUBLIC")
    up = f"/api/v1/{m}?updateMask="
    e.go("X1-bob-content", "bob", "PATCH", up + "content", {"content": "bob wrote"})
    e.go("X1-bob-pin", "bob", "PATCH", up + "pinned", {"pinned": True})
    e.go("X1-bob-archive", "bob", "PATCH", up + "state", {"state": "ARCHIVED"})
    e.go("X1-anon-content", "anon", "PATCH", up + "content", {"content": "anon wrote"})
    e.go("X1-admin-content", "admin", "PATCH", up + "content", {"content": "admin wrote"}, show=vf)
    e.go("X1-admin-vis", "admin", "PATCH", up + "visibility", {"visibility": "PROTECTED"}, show=vf)
    e.go("X1-admin-pin", "admin", "PATCH", up + "pinned", {"pinned": True}, show=vf)
    e.go("X1-admin-archive", "admin", "PATCH", up + "state", {"state": "ARCHIVED"}, show=vf)
    e.go("X1-owner-sees", "alice", "GET", f"/api/v1/{m}", show=vf)
    e.go("X1-unknown-mask", "alice", "PATCH", up + "colour", {"content": "x"})
    e.go("X1-empty-mask", "alice", "PATCH", f"/api/v1/{m}", {"content": "no mask"}, show=vf)
    e.go("X1-bad-enum", "alice", "PATCH", up + "visibility", {"visibility": "SECRET"}, show=vf)
    e.go("X1-mask-no-body-field", "alice", "PATCH", up + "content", {}, show=vf)
    e.go("X1-owner-after", "alice", "GET", f"/api/v1/{m}", show=vf)
    e.go("X1-no-visibility-create", "alice", "POST", "/api/v1/memos", {"content": "x"}, show=vf)
    e.go(
        "X1-bad-visibility-create",
        "alice",
        "POST",
        "/api/v1/memos",
        {"content": "x", "visibility": "SPACE"},
        show=vf,
    )
    e.go("X1-anon-create", "anon", "POST", "/api/v1/memos", {"content": "x"})
    e.go("X1-empty-content-create", "alice", "POST", "/api/v1/memos", {"content": ""}, show=vf)


def s_limits(e: Env) -> None:
    """X2: the content length limit, in bytes or characters, and how it can be changed."""
    st, body, _ = e.admin.call("GET", "/api/v1/instance/settings/MEMO_RELATED")
    limit = int(body.get("memoRelatedSetting", {}).get("contentLengthLimit", 0) or 0)
    e.R.rec("X2-limit", e.mode, "admin", "GET", "settings/MEMO_RELATED", st, {"limit": limit})
    if not limit:
        return

    def post(tag: str, text: str, who: str = "alice", path: str = "/api/v1/memos") -> None:
        e.go(
            tag + f"-len{len(text)}-bytes{len(text.encode())}",
            who,
            "POST",
            path,
            {"content": text, "visibility": "PUBLIC"},
            show=lambda b: {"ok": True},
        )

    post("X2-ascii-at-limit", "a" * limit)
    post("X2-ascii-over", "a" * (limit + 1))
    post("X2-accent-under-chars", "é" * (limit // 2 + 1))
    post("X2-cjk-under-chars", "字" * (limit // 3 + 1))
    post("X2-cjk-at-bytes", "字" * (limit // 3))
    host = e.memo("X2 host", "PUBLIC")
    post("X2-comment-over", "a" * (limit + 1), "bob", f"/api/v1/{host}/comments")
    e.go(
        "X2-update-over",
        "alice",
        "PATCH",
        f"/api/v1/{host}?updateMask=content",
        {"content": "a" * (limit + 1)},
    )
    # lower the limit through the admin API, then try again
    set_body = {
        "name": "instance/settings/MEMO_RELATED",
        "memoRelatedSetting": {"contentLengthLimit": 100},
    }
    e.go(
        "X2-admin-lower-limit",
        "admin",
        "PATCH",
        "/api/v1/instance/settings/MEMO_RELATED?updateMask=memoRelatedSetting",
        set_body,
        show=lambda b: {"limit": b.get("memoRelatedSetting", {}).get("contentLengthLimit")},
    )
    e.go(
        "X2-get-after-lower",
        "admin",
        "GET",
        "/api/v1/instance/settings/MEMO_RELATED",
        show=lambda b: {"limit": b.get("memoRelatedSetting", {}).get("contentLengthLimit")},
    )
    post("X2-after-lower-150", "a" * 150)
    post("X2-after-lower-8193", "a" * 8193)
    e.go(
        "X2-admin-raise-limit",
        "admin",
        "PATCH",
        "/api/v1/instance/settings/MEMO_RELATED?updateMask=memoRelatedSetting",
        {
            "name": "instance/settings/MEMO_RELATED",
            "memoRelatedSetting": {"contentLengthLimit": 20000},
        },
        show=lambda b: {"limit": b.get("memoRelatedSetting", {}).get("contentLengthLimit")},
    )
    post("X2-after-raise-10000", "a" * 10000)
    post("X2-after-raise-20001", "a" * 20001)
    e.go(
        "X2-admin-restore-limit",
        "admin",
        "PATCH",
        "/api/v1/instance/settings/MEMO_RELATED?updateMask=memoRelatedSetting",
        {
            "name": "instance/settings/MEMO_RELATED",
            "memoRelatedSetting": {"contentLengthLimit": limit},
        },
        show=lambda b: {"limit": b.get("memoRelatedSetting", {}).get("contentLengthLimit")},
    )
    e.go("X2-bob-sets-limit", "bob", "PATCH", "/api/v1/instance/settings/MEMO_RELATED", set_body)


def s_defaults(e: Env) -> None:
    """X3: user default visibility and what new memos and comments take from it."""
    for who in ("alice", "bob"):
        e.go(
            f"X3-{who}-setting-before",
            who,
            "GET",
            f"/api/v1/users/{who}/settings/GENERAL",
            show=lambda b: {"general": b.get("generalSetting")},
        )
    e.go(
        "X3-alice-default-public",
        "alice",
        "PATCH",
        "/api/v1/users/alice/settings/GENERAL?updateMask=generalSetting.memoVisibility",
        {
            "name": "users/alice/settings/GENERAL",
            "generalSetting": {"memoVisibility": "PUBLIC"},
        },
        show=lambda b: {"general": b.get("generalSetting")},
    )
    e.go(
        "X3-bob-default-public",
        "bob",
        "PATCH",
        "/api/v1/users/bob/settings/GENERAL?updateMask=generalSetting.memoVisibility",
        {"name": "users/bob/settings/GENERAL", "generalSetting": {"memoVisibility": "PUBLIC"}},
        show=lambda b: {"general": b.get("generalSetting")},
    )
    e.go(
        "X3-alice-edit-bobs-setting",
        "alice",
        "PATCH",
        "/api/v1/users/bob/settings/GENERAL?updateMask=generalSetting.memoVisibility",
        {"name": "users/bob/settings/GENERAL", "generalSetting": {"memoVisibility": "PRIVATE"}},
    )
    for who in ("alice", "bob"):
        e.go(
            f"X3-{who}-setting-after",
            who,
            "GET",
            f"/api/v1/users/{who}/settings/GENERAL",
            show=lambda b: {"general": b.get("generalSetting")},
        )
    e.go(
        "X3-alice-memo-no-visibility",
        "alice",
        "POST",
        "/api/v1/memos",
        {"content": "X3 no visibility given"},
        show=vf,
    )
    prot = e.memo("X3 protected host", "PROTECTED")
    e.go(
        "X3-bob-comment-no-visibility",
        "bob",
        "POST",
        f"/api/v1/{prot}/comments",
        {"content": "bob comment"},
        show=vf,
    )
    e.go(
        "X3-bob-comment-explicit-public",
        "bob",
        "POST",
        f"/api/v1/{prot}/comments",
        {"content": "bob public comment", "visibility": "PUBLIC"},
        show=vf,
    )
    e.go(
        "X3-anon-comment-protected",
        "anon",
        "POST",
        f"/api/v1/{prot}/comments",
        {"content": "anon comment"},
    )
    e.go(
        "X3-anon-comments-list",
        "anon",
        "GET",
        f"/api/v1/{prot}/comments",
        show=lambda b: {"n": len(b.get("memos", []))},
    )
    e.go(
        "X3-bob-comments-list",
        "bob",
        "GET",
        f"/api/v1/{prot}/comments",
        show=lambda b: {"vis": [m["visibility"] for m in b.get("memos", [])]},
    )
    e.go(
        "X3-bad-setting-value",
        "alice",
        "PATCH",
        "/api/v1/users/alice/settings/GENERAL?updateMask=generalSetting.memoVisibility",
        {"name": "users/alice/settings/GENERAL", "generalSetting": {"memoVisibility": "SECRET"}},
    )


def s_edit_through_link(e: Env) -> None:
    """X4: a share link follows edits to visibility and attachment list; delete one attachment."""
    memo = e.memo("X4 shared memo", "PRIVATE")
    a1 = e.attach(memo, "file one", "one.txt")
    # second attachment, added through the memo's attachment list
    att = e.alice.call(
        "POST",
        "/api/v1/attachments",
        {
            "filename": "two.txt",
            "type": "text/plain",
            "content": base64.b64encode(b"file two").decode(),
        },
    )[1]
    a2 = att["name"].split("/")[-1]
    e.alice.call(
        "PATCH",
        f"/api/v1/{memo}/attachments",
        {"name": memo, "attachments": [{"name": f"attachments/{a1}"}, {"name": att["name"]}]},
    )
    tok = e.share(memo)

    def link(tag: str) -> None:
        e.go(
            tag,
            "anon",
            "GET",
            f"/api/v1/shares/{tok}/memo",
            show=lambda b: {
                "vis": b.get("visibility"),
                "atts": sorted(x.get("filename", "") for x in b.get("attachments", [])),
                "content": b.get("content", "")[:30],
            },
        )

    link("X4-link-initial")
    e.go(
        "X4-set-public",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=visibility",
        {"visibility": "PUBLIC"},
        show=vis_of,
    )
    link("X4-link-after-public")
    e.go(
        "X4-set-private",
        "alice",
        "PATCH",
        f"/api/v1/{memo}?updateMask=visibility",
        {"visibility": "PRIVATE"},
        show=vis_of,
    )
    e.go(
        "X4-drop-second-from-list",
        "alice",
        "PATCH",
        f"/api/v1/{memo}/attachments",
        {"name": memo, "attachments": [{"name": f"attachments/{a1}"}]},
    )
    link("X4-link-after-list-edit")
    e.go("X4-file2-owner", "alice", "GET", f"/file/attachments/{a2}/two.txt", show=lambda b: 1)
    e.go(
        "X4-file2-with-token",
        "anon",
        "GET",
        f"/file/attachments/{a2}/two.txt?share_token={tok}",
        show=lambda b: 1,
    )
    e.go(
        "X4-file1-with-token",
        "anon",
        "GET",
        f"/file/attachments/{a1}/one.txt?share_token={tok}",
        show=lambda b: {"body": str(b)[:10]},
    )
    e.go("X4-delete-attachment-record", "alice", "DELETE", f"/api/v1/attachments/{a1}")
    link("X4-link-after-attachment-delete")
    e.go("X4-file1-after", "alice", "GET", f"/file/attachments/{a1}/one.txt")
    e.go(
        "X4-file1-token-after",
        "anon",
        "GET",
        f"/file/attachments/{a1}/one.txt?share_token={tok}",
    )
    e.go(
        "X4-share-list",
        "alice",
        "GET",
        f"/api/v1/{memo}/shares",
        show=lambda b: {"n": len(b.get("memoShares", []))},
    )
    e.go("X4-memo-still", "alice", "GET", f"/api/v1/{memo}", show=vf)
    MASK.register(tok, "x4tok")


def main() -> None:
    rel = sys.argv[1]
    rec = Recorder(rel)
    for mode in ("pub", "priv"):
        e = Env(rel, mode, rec)
        for fn in (s_update_rules, s_limits, s_defaults, s_edit_through_link):
            try:
                fn(e)
            except Exception as exc:  # noqa: BLE001  # keep going; the log shows where it stopped
                rec.rec("ERR", mode, "-", fn.__name__, "-", 0, repr(exc)[:200])
    rec.save(str(HERE / f"observations_{rel}_wave3.json"))


if __name__ == "__main__":
    main()
