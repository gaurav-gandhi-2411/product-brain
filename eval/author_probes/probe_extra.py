"""Small one-off checks that back non-live questions. Usage: probe_extra.py r1|r2.

Output: observations_<release>_extra.json (masked, trimmed).
"""

from __future__ import annotations

import re
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from common import Recorder, ensure_user
from probe_live import Env

HERE = Path(__file__).parent


def main() -> None:
    rel = sys.argv[1]
    rec = Recorder(rel)
    for mode in ("pub", "priv"):
        e = Env(rel, mode, rec)
        # archived memo participation
        memo = e.memo("X01 archived target", "PROTECTED")
        e.go(
            "X01-archive",
            "alice",
            "PATCH",
            f"/api/v1/{memo}?updateMask=state",
            {"state": "ARCHIVED"},
            show=lambda b: {"state": b.get("state")},
        )
        body = {"name": memo, "reaction": {"reactionType": "HEART"}}
        if rel == "r1":
            body["reaction"]["contentId"] = memo
        e.go("X01-react-on-archived", "bob", "POST", f"/api/v1/{memo}/reactions", body)
        e.go(
            "X01-comment-on-archived",
            "bob",
            "POST",
            f"/api/v1/{memo}/comments",
            {"content": "late"},
        )
        # SPACE without a space, and SPACE at R1
        e.go(
            "X02-SPACE-without-space",
            "alice",
            "POST",
            "/api/v1/memos",
            {"content": "no space", "visibility": "SPACE"},
        )
        e.go("X02-spaces-route", "alice", "GET", "/api/v1/spaces")
        # rss content (only meaningful where the route exists)
        pub = e.memo("X03 rss public item", "PUBLIC")
        e.memo("X03 rss protected item", "PROTECTED")
        e.alice.call(
            "POST",
            f"/api/v1/{pub}/comments",
            {"content": "X03 rss comment", "visibility": "PUBLIC"},
        )
        for path in ("/explore/rss.xml", "/u/alice/rss.xml", "/u/nobody/rss.xml"):
            status, text, hdrs = e.anon.call("GET", path, raw=True)
            txt = text.decode("utf-8", "replace")
            rec.rec(
                "X03-rss",
                mode,
                "anon",
                "GET",
                path,
                status,
                {
                    "items": len(re.findall("<item>", txt)),
                    "has_public": "X03 rss public item" in txt,
                    "has_protected": "X03 rss protected item" in txt,
                    "has_comment": "X03 rss comment" in txt,
                    "ct": hdrs.get("Content-Type", "")[:30],
                },
            )
        if rel == "r1" and mode == "pub":
            # the feed is cached per URL, so a memo published after the first fetch is missing
            erin = ensure_user(e.base, e.admin, "erin", "USER")
            stamp = str(int(time.time()))
            erin.call(
                "POST", "/api/v1/memos", {"content": f"X07 first {stamp}", "visibility": "PUBLIC"}
            )
            for label in ("first-fetch", "after-new-memo"):
                if label == "after-new-memo":
                    erin.call(
                        "POST",
                        "/api/v1/memos",
                        {"content": f"X07 second {stamp}", "visibility": "PUBLIC"},
                    )
                status, text, _ = e.anon.call("GET", "/u/erin/rss.xml", raw=True)
                txt = text.decode("utf-8", "replace")
                rec.rec(
                    f"X07-rss-cache-{label}",
                    mode,
                    "anon",
                    "GET",
                    "/u/erin/rss.xml",
                    status,
                    {"items": txt.count("<item>"), "has_second": f"X07 second {stamp}" in txt},
                )
        # cache headers on a public memo file
        aid = e.attach(pub, "x04 file")
        for who in ("anon", "alice"):
            e.go(
                "X04-public-file",
                who,
                "GET",
                f"/file/attachments/{aid}/a.txt",
                show=lambda b: {"body": str(b)[:10]},
            )
        # users endpoint for anonymous
        e.go(
            "X05-user-profile",
            "anon",
            "GET",
            "/api/v1/users/alice",
            show=lambda b: {"name": b.get("name")},
        )
        e.go(
            "X05-instance-setting-general",
            "anon",
            "GET",
            "/api/v1/instance/settings/GENERAL",
            show=lambda b: sorted(b.get("generalSetting", b).keys())[:12],
        )
        e.go(
            "X05-memo-related-setting",
            "bob",
            "GET",
            "/api/v1/instance/settings/MEMO_RELATED",
            show=lambda b: sorted(b.get("memoRelatedSetting", b).keys()),
        )
        # an expiry far in the future
        far = (datetime.now(UTC) + timedelta(days=400)).strftime("%Y-%m-%dT%H:%M:%SZ")
        e.go(
            "X06-far-expiry",
            "alice",
            "POST",
            f"/api/v1/{pub}/shares",
            {"expireTime": far},
            show=lambda b: {"created": True},
        )
        e.go("X06-bob-share-public-memo", "bob", "POST", f"/api/v1/{pub}/shares", {})
        # many shares on one memo
        for _ in range(3):
            e.alice.call("POST", f"/api/v1/{pub}/shares", {})
        e.go(
            "X06-list-many",
            "alice",
            "GET",
            f"/api/v1/{pub}/shares",
            show=lambda b: {"count": len(b.get("memoShares", []))},
        )
    # revoking a share link leaves the memo and its files alone
    env = Env(rel, "pub", rec)
    keep = env.memo("X09 revoke keeps files", "PRIVATE")
    kid = env.attach(keep, "x09 file")
    ktok = env.share(keep)
    env.go("X09-revoke", "alice", "DELETE", f"/api/v1/{keep}/shares/{ktok}")
    env.go(
        "X09-owner-file-after-revoke",
        "alice",
        "GET",
        f"/file/attachments/{kid}/a.txt",
        show=lambda b: {"body": str(b)[:10]},
    )
    env.go(
        "X09-owner-memo-after-revoke",
        "alice",
        "GET",
        f"/api/v1/{keep}",
        show=lambda b: {"attachments": len(b.get("attachments", []))},
    )
    if rel == "r2":
        sid = f"pbqx{int(time.time())}"
        sp = f"spaces/{sid}"
        env.go(
            "X10-create-space",
            "alice",
            "POST",
            f"/api/v1/spaces?spaceId={sid}",
            {"title": "x10"},
            show=lambda b: {"role": b.get("currentUserRole")},
        )
        sm = env.memo("X10 space memo", "SPACE", space=sp)
        env.go(
            "X10-clear-space-only",
            "alice",
            "PATCH",
            f"/api/v1/{sm}?updateMask=space",
            {"space": ""},
        )
        env.go(
            "X10-withdraw-with-visibility",
            "alice",
            "PATCH",
            f"/api/v1/{sm}?updateMask=space,visibility",
            {"space": "", "visibility": "PRIVATE"},
            show=lambda b: {"visibility": b.get("visibility"), "space": b.get("space")},
        )
        env.go(
            "X10-visibility-only-to-space",
            "alice",
            "PATCH",
            f"/api/v1/{sm}?updateMask=visibility",
            {"visibility": "SPACE"},
        )
        env.go("X10-delete-space", "alice", "DELETE", f"/api/v1/{sp}")
    # write budget: 130 share creations in a burst by one throwaway user on the public container
    pub_env = Env(rel, "pub", rec)
    frank = ensure_user(pub_env.base, pub_env.admin, "frank", "USER")
    _, fm, _ = frank.call("POST", "/api/v1/memos", {"content": "X08 burst", "visibility": "PUBLIC"})
    codes: dict[int, int] = {}
    last_body = ""
    for _ in range(130):
        status, body, _ = frank.call("POST", f"/api/v1/{fm['name']}/shares", {})
        codes[status] = codes.get(status, 0) + 1
        if status != 200:
            last_body = str(body)
    rec.rec(
        "X08-share-burst-130",
        "pub",
        "frank",
        "POST",
        "/api/v1/memos/<id>/shares",
        200,
        {"status_counts": codes, "refusal": last_body[:200]},
    )
    rec.save(str(HERE / f"observations_{rel}_extra.json"))


if __name__ == "__main__":
    main()
