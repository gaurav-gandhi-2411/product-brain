from __future__ import annotations

import json
import time
from typing import Any

from brain.live.api import Resp, call, sign_in
from brain.live.records import make_obs, now_iso, obs_id
from brain.live.seed import USERS, token_of

ACTORS = ("admin", "alice", "bob")


class Prober:
    """Runs requests as one of admin/alice/bob/guest and keeps a record per request."""

    def __init__(self, release: str, mode: str, base: str, seed: dict[str, Any]) -> None:
        self.release, self.mode, self.base, self.seed = release, mode, base, seed
        self.tok: dict[str, str | None] = {"guest": None}
        for u in ACTORS:
            self.tok[u] = sign_in(base, u, USERS[u])
        self.obs: list[dict[str, Any]] = []
        self.last: Resp | None = None

    def memo(self, key: str) -> str:
        return str(self.seed["memos"][key])

    def share(self, key: str) -> str:
        return token_of(self.seed["shares"][key])

    def file(self, key: str) -> str:
        a = self.seed["attachments"][key]
        return f"/file/attachments/{a['name'].split('/')[1]}/{a['filename']}"

    def go(
        self, actor: str, label: str, method: str, path: str, body: Any = None,
    ) -> Resp:  # fmt: skip
        r = call(self.base, method, path, token=self.tok[actor], body=body)
        shown = r.text
        ctype = r.headers.get("Content-Type", "")
        if r.status == 200 and not any(k in ctype for k in ("json", "xml", "text", "html")):
            shown = f"[{ctype or chr(63)} {len(r.raw)} bytes]"  # no binary in excerpts
        self.obs.append(make_obs(
            release=self.release, mode=self.mode, actor=actor, label=label,
            request=f"{method} {path}", status=r.status, body=shown, at=now_iso(),
        ))  # fmt: skip
        self.last = r
        return r


def static_probes(p: Prober) -> None:
    g = p.go
    g("guest", "instance_profile", "GET", "/api/v1/instance/profile")
    if p.release != "R1" and p.last is not None:
        # the profile excerpt is cut at 300 characters, before accessMode; keep the field itself
        mode = (p.last.json() or {}).get("accessMode")
        p.obs.append(make_obs(
            release=p.release, mode=p.mode, actor="guest", label="instance_profile_access_mode",
            request="GET /api/v1/instance/profile (accessMode field)", status=p.last.status,
            body=json.dumps({"accessMode": mode}),
        ))  # fmt: skip
    for s in ("GENERAL", "MEMO_RELATED", "STORAGE"):
        g("guest", f"instance_setting_{s.lower()}", "GET", f"/api/v1/instance/settings/{s}")
    g("alice", "user_setting_general", "GET", "/api/v1/users/alice/settings/GENERAL")
    g("bob", "user_setting_general", "GET", "/api/v1/users/bob/settings/GENERAL")
    g("bob", "other_user_setting_general", "GET", "/api/v1/users/alice/settings/GENERAL")

    for key in ("private", "protected", "public"):
        m = p.memo(key)
        g("guest", f"get_memo_{key}", "GET", f"/api/v1/{m}")
        g("bob", f"get_memo_{key}", "GET", f"/api/v1/{m}")
        g("admin", f"get_memo_{key}", "GET", f"/api/v1/{m}")
        g("guest", f"list_comments_{key}", "GET", f"/api/v1/{m}/comments")
        g("guest", f"file_{key}", "GET", p.file(key))
    g("alice", "get_memo_private", "GET", f"/api/v1/{p.memo('private')}")
    g("guest", "file_private_thumbnail", "GET", p.file("private") + "?thumbnail=true")
    g("bob", "file_private", "GET", p.file("private"))
    g("bob", "file_protected", "GET", p.file("protected"))
    g("alice", "file_private", "GET", p.file("private"))
    g("guest", "list_attachments_private_memo", "GET", f"/api/v1/{p.memo('private')}/attachments")

    g("guest", "list_memos", "GET", "/api/v1/memos?pageSize=50")
    g("bob", "list_memos", "GET", "/api/v1/memos?pageSize=50")
    g("alice", "list_memos", "GET", "/api/v1/memos?pageSize=50")
    g("admin", "list_memos", "GET", "/api/v1/memos?pageSize=50")
    g("guest", "list_memos_filter_alice", "GET",
      "/api/v1/memos?pageSize=50&filter=creator_id%20%3D%3D%202")  # fmt: skip
    g("guest", "list_memos_filter_public", "GET",
      "/api/v1/memos?pageSize=50&filter=visibility%20%3D%3D%20%22PUBLIC%22")  # fmt: skip

    g("guest", "comment_on_public", "POST", f"/api/v1/{p.memo('public')}/comments",
      {"content": "guest comment", "visibility": "PUBLIC"})  # fmt: skip
    g("bob", "comment_on_private", "POST", f"/api/v1/{p.memo('private')}/comments",
      {"content": "bob comment", "visibility": "PUBLIC"})  # fmt: skip
    g("guest", "react_on_public", "POST", f"/api/v1/{p.memo('public')}/reactions",
      {"reaction": {"contentId": p.memo("public"), "reactionType": "HEART"}})  # fmt: skip

    # share links
    tk, tf = p.share("private"), p.share("protected")
    g("guest", "shared_memo_private_valid", "GET", f"/api/v1/shares/{tk}/memo")
    g("bob", "shared_memo_private_valid", "GET", f"/api/v1/shares/{tk}/memo")
    g("guest", "shared_memo_protected_valid", "GET", f"/api/v1/shares/{tf}/memo")
    g("guest", "shared_memo_bad_token", "GET", "/api/v1/shares/notatoken123/memo")
    g("guest", "file_private_with_own_share", "GET", f"{p.file('private')}?share_token={tk}")
    g("guest", "file_private_thumb_with_own_share", "GET",
      f"{p.file('private')}?thumbnail=true&share_token={tk}")  # fmt: skip
    g("guest", "file_protected_with_private_memo_share", "GET",
      f"{p.file('protected')}?share_token={tk}")  # fmt: skip
    g("guest", "file_private_with_bad_share", "GET", f"{p.file('private')}?share_token=zzz")
    g("guest", "list_shares_private", "GET", f"/api/v1/{p.memo('private')}/shares")
    g("bob", "list_shares_private", "GET", f"/api/v1/{p.memo('private')}/shares")
    g("alice", "list_shares_private", "GET", f"/api/v1/{p.memo('private')}/shares")
    g("admin", "list_shares_private", "GET", f"/api/v1/{p.memo('private')}/shares")
    g("bob", "create_share_on_alice_memo", "POST", f"/api/v1/{p.memo('public')}/shares", {})
    g("guest", "create_share", "POST", f"/api/v1/{p.memo('public')}/shares", {})
    g("alice", "create_share_past_expiry", "POST", f"/api/v1/{p.memo('public')}/shares",
      {"expireTime": "2020-01-01T00:00:00Z"})  # fmt: skip
    g("alice", "share_on_public_memo", "POST", f"/api/v1/{p.memo('public')}/shares", {})

    # rss: R1 docs say it needs the instance url
    g("guest", "rss_explore", "GET", "/explore/rss.xml")
    g("guest", "rss_user_alice", "GET", "/u/alice/rss.xml")
    g("guest", "rss_user_bob", "GET", "/u/bob/rss.xml")
    g("guest", "rss_user_missing", "GET", "/u/nobody/rss.xml")
    g("bob", "rss_explore_signed_in", "GET", "/explore/rss.xml")

    # users surface
    g("guest", "get_user_alice", "GET", "/api/v1/users/alice")
    g("guest", "signup_anonymous", "POST", "/api/v1/users",
      {"username": "carol", "password": "pbl-carol-pw1", "role": "USER"})  # fmt: skip
    g("guest", "list_users", "GET", "/api/v1/users")
    g("guest", "user_stats_alice", "GET", "/api/v1/users/alice:getStats")
    g("guest", "all_user_stats", "GET", "/api/v1/users:stats")
    g("guest", "avatar_alice", "GET", "/file/users/alice/avatar")
    g("guest", "instance_stats", "GET", "/api/v1/instance/stats")

    # things that only exist at R2: expect not found
    for route in ("/api/v1/spaces", "/api/v1/spaces/default", "/api/v1/spaces/default/members",
                  "/api/v1/users/alice/spaces", "/api/v1/instance/settings/ACCESS_MODE"):  # fmt: skip
        g("guest", "route" + route.replace("/", "_").replace(":", "_"), "GET", route)
    g("alice", "spaces_list", "GET", "/api/v1/spaces")
    g("admin", "spaces_list", "GET", "/api/v1/spaces")
    if p.release != "R1":
        # R2 equivalents: the access setting that replaced the instance-url switch, bob's list
        g("guest", "instance_setting_access", "GET", "/api/v1/instance/settings/ACCESS")
        g("bob", "spaces_list", "GET", "/api/v1/spaces")
        g("alice", "route_api_v1_users_alice_spaceInvitations", "GET",
          "/api/v1/users/alice/spaceInvitations")  # fmt: skip


def timed_probes(p: Prober, wait_s: float = 6.0) -> None:
    """Sequences that change state: expiry, visibility flips, revoke, delete."""
    g = p.go
    # near-future expiry, the only expiry the API lets me create
    exp = time.gmtime(time.time() + wait_s)
    r = g("alice", "create_share_expiring", "POST", f"/api/v1/{p.memo('private')}/shares",
          {"expireTime": time.strftime("%Y-%m-%dT%H:%M:%SZ", exp)})  # fmt: skip
    j = r.json() or {}
    if r.status == 200 and j.get("name"):
        t = token_of(j["name"])
        g("guest", "expiring_share_before", "GET", f"/api/v1/shares/{t}/memo")
        g("guest", "expiring_file_before", "GET", f"{p.file('private')}?share_token={t}")
        time.sleep(wait_s + 1.5)
        g("guest", "expiring_share_after", "GET", f"/api/v1/shares/{t}/memo")
        g("guest", "expiring_file_after", "GET", f"{p.file('private')}?share_token={t}")
        g("alice", "expiring_share_listed_after", "GET", f"/api/v1/{p.memo('private')}/shares")

    # PRIVATE -> PUBLIC -> PRIVATE with a live share token
    m, t = p.memo("flip"), p.share("flip")
    g("guest", "flip_share_while_private", "GET", f"/api/v1/shares/{t}/memo")
    g("guest", "flip_direct_while_private", "GET", f"/api/v1/{m}")
    g("alice", "flip_to_public", "PATCH", f"/api/v1/{m}?updateMask=visibility",
      {"visibility": "PUBLIC"})  # fmt: skip
    g("guest", "flip_share_while_public", "GET", f"/api/v1/shares/{t}/memo")
    g("guest", "flip_direct_while_public", "GET", f"/api/v1/{m}")
    g("guest", "flip_file_while_public", "GET", p.file("flip"))
    g("alice", "flip_to_protected", "PATCH", f"/api/v1/{m}?updateMask=visibility",
      {"visibility": "PROTECTED"})  # fmt: skip
    g("guest", "flip_share_while_protected", "GET", f"/api/v1/shares/{t}/memo")
    g("guest", "flip_direct_while_protected", "GET", f"/api/v1/{m}")
    g("alice", "flip_back_to_private", "PATCH", f"/api/v1/{m}?updateMask=visibility",
      {"visibility": "PRIVATE"})  # fmt: skip
    g("guest", "flip_share_after_back_private", "GET", f"/api/v1/shares/{t}/memo")
    g("guest", "flip_direct_after_back_private", "GET", f"/api/v1/{m}")
    g("guest", "flip_file_after_back_private", "GET", p.file("flip"))
    g(
        "guest",
        "flip_file_with_share_after_back_private",
        "GET",
        f"{p.file('flip')}?share_token={t}",
    )

    # revoke
    rv = p.seed["shares"]["revoked"]
    t = token_of(rv)
    g("guest", "revoke_before", "GET", f"/api/v1/shares/{t}/memo")
    g("alice", "revoke_delete_share", "DELETE", f"/api/v1/{rv}")
    g("guest", "revoke_after", "GET", f"/api/v1/shares/{t}/memo")
    g("guest", "revoke_other_share_still_works", "GET", f"/api/v1/shares/{p.share('private')}/memo")

    # an admin cannot read alice's private memo (403 above) but can mint a link to it
    r = g("admin", "share_on_alice_private", "POST", f"/api/v1/{p.memo('private')}/shares", {})
    j = r.json() or {}
    if r.status == 200 and j.get("name"):
        g("admin", "read_own_minted_share", "GET", f"/api/v1/shares/{token_of(j['name'])}/memo")

    # delete the memo under a live share
    m, t = p.memo("gone"), p.share("gone")
    g("guest", "gone_share_before", "GET", f"/api/v1/shares/{t}/memo")
    g("alice", "gone_delete_memo", "DELETE", f"/api/v1/{m}")
    g("guest", "gone_share_after", "GET", f"/api/v1/shares/{t}/memo")
    g("guest", "gone_file_with_share_after", "GET", f"{p.file('gone')}?share_token={t}")
    g("alice", "gone_get_memo_after", "GET", f"/api/v1/{m}")


def run_probes(release: str, mode: str, base: str, seed: dict[str, Any]) -> list[dict[str, Any]]:
    p = Prober(release, mode, base, seed)
    static_probes(p)
    timed_probes(p)
    return p.obs


def derive_probes(obs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Turn observations into probe rows: what I looked for, where, and what I found."""
    out: list[dict[str, Any]] = []
    by = {o["id"]: o for o in obs}
    release = obs[0]["release"] if obs else "R1"

    def add(question: str, ids: list[str], result: str) -> None:
        out.append({"question": question, "sources": ids, "result": result})

    for mode in ("pub", "priv"):
        prof = by.get(obs_id(release, mode, "guest", "instance_profile"))
        if prof:
            # R2 keeps the field in its own observation because the excerpt cuts the profile short
            field = by.get(obs_id(release, mode, "guest", "instance_profile_access_mode"), prof)
            has = '"accessmode":"' in field["body_excerpt"].lower().replace(" ", "")
            add(f"instance profile exposes accessMode ({mode})", [field["id"]],
                "found" if has else "not_found")  # fmt: skip
        ids = [o["id"] for o in obs if o["mode"] == mode and "spaces" in o["id"]]
        if ids:
            ok = all(by[i]["status"] == 404 for i in ids)
            add(f"spaces api route exists ({mode})", ids, "not_found" if ok else "found")
        for lab, q in (("rss_explore", "explore rss feed"), ("rss_user_alice", "user rss feed")):
            o = by.get(obs_id(release, mode, "guest", lab))
            if o:
                add(f"{q} served ({mode})", [o["id"]],
                    "found" if o["status"] == 200 else "not_found")  # fmt: skip
        # R1 probed a made-up ACCESS_MODE key; R2 has the real ACCESS key
        lab = "instance_setting_access"
        if release == "R1":
            lab = "route_api_v1_instance_settings_ACCESS_MODE"
        o = by.get(obs_id(release, mode, "guest", lab))
        if o:
            add(f"access mode instance setting ({mode})", [o["id"]],
                "not_found" if o["status"] in (404, 400) else "found")  # fmt: skip
    return out
