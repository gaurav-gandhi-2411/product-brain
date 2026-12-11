from __future__ import annotations

import json
import sys
from typing import Any

from playwright.sync_api import sync_playwright

from brain.db import ROOT
from brain.live import containers
from brain.live.api import Resp, call, sign_in
from brain.live.records import make_obs, now_iso
from brain.live.seed import PNG_B64
from brain.live.seed import USERS as BASE_USERS
from brain.redact import mask

# Small R2 reference capture for the eval gold answers. It never touches brain.db.
USERS = {**BASE_USERS, "dave": "pbl-dave-pw1"}
SPACE_ID = "pbl-team"
OUT = ROOT / "data" / "raw" / "r2_peek.json"


class Peek:
    def __init__(self, mode: str, base: str) -> None:
        self.mode, self.base = mode, base
        self.tok: dict[str, str | None] = {"guest": None}
        self.obs: list[dict[str, Any]] = []
        self.ids: dict[str, Any] = {}

    def go(self, actor: str, label: str, method: str, path: str, body: Any = None) -> Resp:
        r = call(self.base, method, path, token=self.tok[actor], body=body)
        shown = r.text
        ctype = r.headers.get("Content-Type", "")
        if r.status == 200 and not any(k in ctype for k in ("json", "xml", "text", "html")):
            shown = f"[{ctype or '?'} {len(r.raw)} bytes]"
        # tokens are masked before they reach disk, even though the file is gitignored
        self.obs.append(make_obs(
            release="R2", mode=self.mode, actor=actor, label=label,
            request=mask(f"{method} {path}"), status=r.status, body=mask(shown), at=now_iso(),
        ))  # fmt: skip
        return r

    def need(self, r: Resp, what: str) -> Any:
        if r.status != 200:
            raise RuntimeError(f"{self.mode} {what}: {r.status} {r.text[:200]}")
        return r.json()


def seed(p: Peek) -> None:
    for u in ("admin", "alice", "bob", "dave"):
        role = "ADMIN" if u == "admin" else "USER"
        r = call(p.base, "POST", "/api/v1/users",
                 body={"username": u, "password": USERS[u], "role": role})  # fmt: skip
        if r.status != 200:
            raise RuntimeError(f"create {u}: {r.status} {r.text[:200]}")
    for u, pw in USERS.items():
        p.tok[u] = sign_in(p.base, u, pw)
    ids = p.ids

    def mk(owner: str, key: str, content: str, vis: str, extra: dict[str, Any] | None = None):
        a = p.need(call(p.base, "POST", "/api/v1/attachments", token=p.tok[owner],
                        body={"filename": f"{key}.png", "type": "image/png",
                              "content": PNG_B64}), f"att {key}")  # fmt: skip
        body = {"content": content, "visibility": vis, "attachments": [{"name": a["name"]}]}
        body.update(extra or {})
        m = p.need(call(p.base, "POST", "/api/v1/memos", token=p.tok[owner], body=body),
                   f"memo {key}")  # fmt: skip
        ids[key] = m["name"]
        ids[f"att_{key}"] = f"/file/attachments/{a['name'].split('/')[1]}/{key}.png"

    mk("alice", "private", "alice private note #pbl", "PRIVATE")
    mk("alice", "protected", "alice protected note #pbl", "PROTECTED")
    mk("alice", "public", "alice public note #pbl", "PUBLIC")
    mk("alice", "flip", "alice flip note #pbl", "PRIVATE")
    mk("alice", "mover", "alice mover note #pbl", "PROTECTED")
    for k in ("private", "protected", "flip"):
        r = p.need(call(p.base, "POST", f"/api/v1/{ids[k]}/shares", token=p.tok["alice"],
                        body={}), f"share {k}")  # fmt: skip
        ids[f"share_{k}"] = r["name"].rsplit("/", 1)[-1]


def sp(p: Peek) -> None:
    g = p.go
    ids = p.ids
    g("alice", "space_create", "POST", f"/api/v1/spaces?spaceId={SPACE_ID}",
      {"title": "Team", "description": "pbl space"})  # fmt: skip
    g("alice", "space_get_creator", "GET", f"/api/v1/spaces/{SPACE_ID}")
    g("bob", "space_get_before_invite", "GET", f"/api/v1/spaces/{SPACE_ID}")
    g("alice", "invite_bob", "POST", f"/api/v1/spaces/{SPACE_ID}/invitations",
      {"invitee": "users/bob", "role": "USER"})  # fmt: skip
    g("bob", "space_get_pending_invite", "GET", f"/api/v1/spaces/{SPACE_ID}")
    g("bob", "invitations_list_own", "GET", "/api/v1/users/bob/spaceInvitations")
    g("bob", "space_memo_before_accept", "GET", "/api/v1/memos?pageSize=5")
    g("bob", "invite_accept", "POST", f"/api/v1/spaces/{SPACE_ID}/invitations/bob:accept", {})
    g("bob", "space_members_as_member", "GET", f"/api/v1/spaces/{SPACE_ID}/members")
    g("dave", "space_members_as_nonmember", "GET", f"/api/v1/spaces/{SPACE_ID}/members")
    g("dave", "space_get_nonmember", "GET", f"/api/v1/spaces/{SPACE_ID}")
    g("guest", "space_get_guest", "GET", f"/api/v1/spaces/{SPACE_ID}")
    g("alice", "spaces_list_alice", "GET", "/api/v1/spaces")
    g("bob", "spaces_list_bob", "GET", "/api/v1/spaces")
    g("dave", "spaces_list_dave", "GET", "/api/v1/spaces")
    g("guest", "spaces_list_guest", "GET", "/api/v1/spaces")
    g("admin", "spaces_list_admin", "GET", "/api/v1/spaces")
    g("admin", "space_get_admin_nonmember", "GET", f"/api/v1/spaces/{SPACE_ID}")
    g("dave", "space_invite_by_nonadmin", "POST", f"/api/v1/spaces/{SPACE_ID}/invitations",
      {"invitee": "users/admin", "role": "USER"})  # fmt: skip

    # memos in the space, one per visibility
    for key, vis in (("sp_space", "SPACE"), ("sp_private", "PRIVATE"),
                     ("sp_protected", "PROTECTED"), ("sp_public", "PUBLIC")):  # fmt: skip
        r = g("alice", f"create_{key}", "POST", "/api/v1/memos",
              {"content": f"alice {key} note #pbl", "visibility": vis,
               "space": f"spaces/{SPACE_ID}"})  # fmt: skip
        if r.status == 200:
            ids[key] = r.json()["name"]
    for key in ("sp_space", "sp_private", "sp_protected", "sp_public"):
        if key not in ids:
            continue
        for actor in ("bob", "dave", "guest", "admin"):
            g(actor, f"get_{key}", "GET", f"/api/v1/{ids[key]}")
    g("alice", "create_space_memo_without_space", "POST", "/api/v1/memos",
      {"content": "alice space memo with no space", "visibility": "SPACE"})  # fmt: skip
    g("dave", "create_space_memo_nonmember", "POST", "/api/v1/memos",
      {"content": "dave memo into space", "visibility": "SPACE",
       "space": f"spaces/{SPACE_ID}"})  # fmt: skip
    for actor in ("bob", "dave", "guest", "alice", "admin"):
        g(actor, "list_memos", "GET", "/api/v1/memos?pageSize=50")
    g("bob", "comment_on_sp_space", "POST", f"/api/v1/{ids['sp_space']}/comments",
      {"content": "bob comment", "visibility": "PRIVATE"})  # fmt: skip
    g("dave", "comment_on_sp_space", "POST", f"/api/v1/{ids['sp_space']}/comments",
      {"content": "dave comment", "visibility": "PRIVATE"})  # fmt: skip
    g("dave", "comment_on_sp_protected", "POST", f"/api/v1/{ids['sp_protected']}/comments",
      {"content": "dave comment", "visibility": "PRIVATE"})  # fmt: skip
    g("bob", "comment_on_sp_protected", "POST", f"/api/v1/{ids['sp_protected']}/comments",
      {"content": "bob comment", "visibility": "PRIVATE"})  # fmt: skip
    g("alice", "sp_space_share_create", "POST", f"/api/v1/{ids['sp_space']}/shares", {})
    g("alice", "sp_protected_share_create", "POST", f"/api/v1/{ids['sp_protected']}/shares", {})

    # moving between spaces and out of a space
    g("alice", "move_into_space", "PATCH",
      f"/api/v1/{ids['mover']}?updateMask=space",
      {"space": f"spaces/{SPACE_ID}"})  # fmt: skip
    g("bob", "mover_get_member_after_move", "GET", f"/api/v1/{ids['mover']}")
    g("alice", "move_out_of_space", "PATCH", f"/api/v1/{ids['mover']}?updateMask=space",
      {"space": ""})  # fmt: skip
    g("alice", "move_space_memo_without_visibility", "PATCH",
      f"/api/v1/{ids['sp_space']}?updateMask=space", {"space": ""})  # fmt: skip
    g("alice", "move_space_memo_out_with_visibility", "PATCH",
      f"/api/v1/{ids['sp_space']}?updateMask=space,visibility",
      {"space": "", "visibility": "PRIVATE"})  # fmt: skip
    g("bob", "get_sp_space_after_unassign", "GET", f"/api/v1/{ids['sp_space']}")
    g("alice", "move_to_unjoined_space", "PATCH", f"/api/v1/{ids['mover']}?updateMask=space",
      {"space": "spaces/doesnotexist"})  # fmt: skip
    g("alice", "set_visibility_space_on_shared", "PATCH",
      f"/api/v1/{ids['flip']}?updateMask=space,visibility",
      {"space": f"spaces/{SPACE_ID}", "visibility": "SPACE"})  # fmt: skip


def acl(p: Peek) -> None:
    g = p.go
    ids = p.ids
    g("guest", "instance_profile", "GET", "/api/v1/instance/profile")
    g("guest", "instance_setting_access", "GET", "/api/v1/instance/settings/ACCESS")
    g("guest", "instance_setting_general", "GET", "/api/v1/instance/settings/GENERAL")
    g("guest", "instance_setting_memo_related", "GET", "/api/v1/instance/settings/MEMO_RELATED")
    g("admin", "instance_setting_memo_related", "GET", "/api/v1/instance/settings/MEMO_RELATED")
    g("admin", "instance_setting_access", "GET", "/api/v1/instance/settings/ACCESS")
    for key in ("private", "protected", "public"):
        for actor in ("guest", "bob", "admin", "alice"):
            g(actor, f"get_memo_{key}", "GET", f"/api/v1/{ids[key]}")
        g("guest", f"list_comments_{key}", "GET", f"/api/v1/{ids[key]}/comments")
        g("guest", f"file_{key}", "GET", ids[f"att_{key}"])
    g("bob", "file_private", "GET", ids["att_private"])
    g("admin", "file_private", "GET", ids["att_private"])
    g("guest", "file_private_thumbnail", "GET", ids["att_private"] + "?thumbnail=true")
    tok = ids["share_private"]
    g("guest", "shared_memo_private_valid", "GET", f"/api/v1/shares/{tok}/memo")
    g("guest", "file_private_with_own_share", "GET", ids["att_private"] + f"?share_token={tok}")
    g("guest", "file_private_thumb_with_own_share", "GET",
      ids["att_private"] + f"?thumbnail=true&share_token={tok}")  # fmt: skip
    g("guest", "file_protected_with_private_memo_share", "GET",
      ids["att_protected"] + f"?share_token={tok}")  # fmt: skip
    g("guest", "shared_memo_bad_token", "GET", "/api/v1/shares/notatoken123/memo")
    g("guest", "list_shares_private", "GET", f"/api/v1/{ids['private']}/shares")
    g("bob", "create_share_on_alice_memo", "POST", f"/api/v1/{ids['public']}/shares", {})
    g("guest", "create_share", "POST", f"/api/v1/{ids['public']}/shares", {})
    # admin and alice's private memo
    r = g("admin", "share_on_alice_private", "POST", f"/api/v1/{ids['private']}/shares", {})
    if r.status == 200:
        t = r.json()["name"].rsplit("/", 1)[-1]
        g("guest", "read_admin_minted_share", "GET", f"/api/v1/shares/{t}/memo")
    g("admin", "list_shares_private", "GET", f"/api/v1/{ids['private']}/shares")
    g("admin", "patch_alice_private_content", "PATCH", f"/api/v1/{ids['private']}?updateMask=content",
      {"content": "admin edited this #pbl"})  # fmt: skip
    g("alice", "get_memo_private_after_admin_edit", "GET", f"/api/v1/{ids['private']}")
    g("admin", "patch_alice_public_visibility", "PATCH",
      f"/api/v1/{ids['public']}?updateMask=visibility", {"visibility": "PRIVATE"})  # fmt: skip
    g("guest", "get_memo_public_after_admin_flip", "GET", f"/api/v1/{ids['public']}")
    g("admin", "delete_alice_protected", "DELETE", f"/api/v1/{ids['protected']}")
    g("alice", "get_memo_protected_after_admin_delete", "GET", f"/api/v1/{ids['protected']}")
    # share link after visibility change
    ft = ids["share_flip"]
    for step, vis in (("to_public", "PUBLIC"), ("to_protected", "PROTECTED"),
                      ("back_private", "PRIVATE")):  # fmt: skip
        g("alice", f"flip_{step}", "PATCH", f"/api/v1/{ids['flip']}?updateMask=visibility",
          {"visibility": vis})  # fmt: skip
        g("guest", f"flip_share_after_{step}", "GET", f"/api/v1/shares/{ft}/memo")
        g("guest", f"flip_direct_after_{step}", "GET", f"/api/v1/{ids['flip']}")
    g("alice", "revoke_delete_share", "DELETE", f"/api/v1/{ids['flip']}/shares/{ft}")
    g("guest", "revoke_after", "GET", f"/api/v1/shares/{ft}/memo")
    # rss
    for path, lab in (("/explore/rss.xml", "rss_explore"), ("/u/alice/rss.xml", "rss_user_alice")):
        g("guest", lab, "GET", path)
    g("bob", "rss_explore_signed_in", "GET", "/explore/rss.xml")
    # signup, public-visibility setting, other probes
    g("guest", "signup_anonymous", "POST", "/api/v1/users",
      {"username": "carol", "password": "pbl-carol-pw1", "role": "USER"})  # fmt: skip
    g("guest", "get_user_alice", "GET", "/api/v1/users/alice")
    g("guest", "all_user_stats", "GET", "/api/v1/users:stats")
    g("guest", "avatar_alice", "GET", "/file/users/alice/avatar")


def extra(p: Peek) -> None:
    g = p.go
    ids = p.ids
    # a memo with a live share cannot become SPACE; flip's own share was revoked earlier
    m = p.need(call(p.base, "POST", "/api/v1/memos", token=p.tok["alice"],
                    body={"content": "alice shared then space #pbl",
                          "visibility": "PROTECTED"}), "memo shared2")  # fmt: skip
    ids["shared2"] = m["name"]
    g("alice", "shared2_share_create", "POST", f"/api/v1/{m['name']}/shares", {})
    g("alice", "shared2_to_space_with_active_share", "PATCH",
      f"/api/v1/{m['name']}?updateMask=space,visibility",
      {"space": f"spaces/{SPACE_ID}", "visibility": "SPACE"})  # fmt: skip
    # members and edits: a Space member is not the author
    g("bob", "patch_alice_sp_protected", "PATCH", f"/api/v1/{ids['sp_protected']}?updateMask=content",
      {"content": "bob edit"})  # fmt: skip
    g("alice", "space_leave_last_admin", "DELETE", f"/api/v1/spaces/{SPACE_ID}/members/alice")
    # deleting a space takes its memos with it
    g("bob", "space2_create", "POST", "/api/v1/spaces?spaceId=pbl-doomed", {"title": "Doomed"})
    r = g("bob", "space2_memo_create", "POST", "/api/v1/memos",
          {"content": "bob doomed memo #pbl", "visibility": "SPACE",
           "space": "spaces/pbl-doomed"})  # fmt: skip
    if r.status == 200:
        mid = r.json()["name"]
        g("bob", "space2_delete", "DELETE", "/api/v1/spaces/pbl-doomed")
        g("bob", "space2_memo_after_delete", "GET", f"/api/v1/{mid}")
    profile_field(p, "profile_access_mode")


def profile_field(p: Peek, label: str) -> None:
    # the profile excerpt is cut at 300 chars, so record the field on its own
    prof = call(p.base, "GET", "/api/v1/instance/profile").json() or {}
    p.obs.append(make_obs(
        release="R2", mode=p.mode, actor="guest", label=label,
        request="GET /api/v1/instance/profile (accessMode field)", status=200,
        body=json.dumps({"accessMode": prof.get("accessMode"),
                         "instanceUrl": prof.get("instanceUrl"),
                         "version": prof.get("version")}),
    ))  # fmt: skip


def flip_access(p: Peek) -> None:
    """Last step per container, since it changes what every later guest read means."""
    g = p.go
    g("admin", "update_setting_access_private", "PATCH",
      "/api/v1/instance/settings/ACCESS?updateMask=access_setting",
      {"name": "instance/settings/ACCESS",
       "accessSetting": {"accessMode": "INSTANCE_ACCESS_MODE_PRIVATE"}})  # fmt: skip
    profile_field(p, "profile_access_mode_after_private")
    g("guest", "get_memo_sp_public_after_access_private", "GET", f"/api/v1/{p.ids['sp_public']}")
    g("guest", "shared_memo_after_access_private", "GET",
      f"/api/v1/shares/{p.ids['share_private']}/memo")  # fmt: skip
    g("admin", "update_setting_access_public", "PATCH",
      "/api/v1/instance/settings/ACCESS?updateMask=access_setting",
      {"name": "instance/settings/ACCESS",
       "accessSetting": {"accessMode": "INSTANCE_ACCESS_MODE_PUBLIC"}})  # fmt: skip
    profile_field(p, "profile_access_mode_after_public")
    g("guest", "get_memo_sp_public_after_access_public", "GET",
      f"/api/v1/{p.ids['sp_public']}")  # fmt: skip


def ui(pw: Any, p: Peek, rows: list[dict[str, Any]]) -> None:
    """Which /file/ requests the shared-memo page makes as a guest (the #6155 check)."""
    tok = p.ids["share_private"]
    b = pw.chromium.launch(headless=True)
    page = b.new_page()
    files: list[str] = []
    page.on("response", lambda r: files.append(f"{r.status} {r.url}") if "/file/" in r.url else 0)
    page.goto(f"{p.base}/memos/shares/{tok}", wait_until="load", timeout=20000)
    page.wait_for_timeout(1800)
    body = "; ".join(mask(f.replace(p.base, "")) for f in files) or "no file requests"
    status = 200 if files and all(f.startswith("200") for f in files) else 401
    rows.append(make_obs(
        release="R2", mode=p.mode, actor="guest", label="ui_share_private_files",
        request="BROWSER /memos/shares/<share-token> file requests", status=status,
        body=body, at=now_iso(),
    ))  # fmt: skip
    b.close()


def main() -> None:
    allobs: list[dict[str, Any]] = []
    specs = {m: containers.spec_for("R2", m) for m in ("pub", "priv")}
    print("existing pbl containers:", containers.list_mine())
    try:
        for mode, spec in specs.items():
            containers.start(spec)
            p = Peek(mode, spec.base)
            seed(p)
            with sync_playwright() as pw:
                ui(pw, p, p.obs)
            acl(p)
            sp(p)
            extra(p)
            flip_access(p)
            # last, because it deletes every memo placed in the space
            p.go("bob", "space_delete_by_member_not_admin", "DELETE", f"/api/v1/spaces/{SPACE_ID}")
            p.go("alice", "space_delete_by_space_admin", "DELETE", f"/api/v1/spaces/{SPACE_ID}")
            p.go(
                "bob", "sp_protected_after_space_delete", "GET", f"/api/v1/{p.ids['sp_protected']}"
            )
            p.go("alice", "mover_after_space_delete", "GET", f"/api/v1/{p.ids['mover']}")
            allobs += p.obs
            print(mode, len(p.obs), "observations")
    finally:
        OUT.write_text(json.dumps(allobs, indent=1), encoding="utf-8")
        print("wrote", OUT, len(allobs))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
