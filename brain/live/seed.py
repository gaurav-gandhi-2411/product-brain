from __future__ import annotations

from typing import Any

from brain.live.api import call, sign_in

# Local-only test credentials for throwaway containers with no volume. Not secrets.
USERS = {"admin": "pbl-admin-pw1", "alice": "pbl-alice-pw1", "bob": "pbl-bob-pw1"}

# 1x1 png, so the attachment gets a real image type and a thumbnail path.
PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5E"
    "rkJggg=="
)

# Fixed content so two runs and two releases are comparable line by line.
MEMOS = {
    "private": ("alice private note about the roadmap #pbl #secret", "PRIVATE"),
    "protected": ("alice protected note for signed-in members #pbl #members", "PROTECTED"),
    "public": ("alice public note anyone can read #pbl #open", "PUBLIC"),
    "public2": ("alice second public note for the feed #pbl #open", "PUBLIC"),
    "bob_public": ("bob public note #pbl #bob", "PUBLIC"),
    "flip": ("alice note that changes visibility #pbl #flip", "PRIVATE"),
    "gone": ("alice note that will be deleted #pbl #gone", "PRIVATE"),
}


def _need(r: Any, what: str, ok: tuple[int, ...] = (200,)) -> Any:
    if r.status not in ok:
        raise RuntimeError(f"seed step '{what}' failed: {r.status} {r.text[:300]}")
    return r.json()


def set_public_access(base: str, admin_token: str, log: list[dict[str, Any]]) -> None:
    """R2 has no env switch for public mode: the admin writes the ACCESS instance setting.

    The profile's accessMode is read before and after so the flip is visible in the seed log.
    """

    def mode() -> str:
        return str((call(base, "GET", "/api/v1/instance/profile").json() or {}).get("accessMode"))

    before = mode()
    r = call(
        base, "PATCH", "/api/v1/instance/settings/ACCESS?updateMask=accessSetting",
        token=admin_token,
        body={"name": "instance/settings/ACCESS",
              "accessSetting": {"accessMode": "INSTANCE_ACCESS_MODE_PUBLIC"}},
    )  # fmt: skip
    _need(r, "set ACCESS public")
    log.append({"step": "set ACCESS public", "status": r.status, "before": before, "after": mode()})


def seed(base: str, public_access: bool = False) -> dict[str, Any]:
    log: list[dict[str, Any]] = []

    def step(what: str, r: Any) -> None:
        log.append({"step": what, "status": r.status})

    # first signup becomes host, so admin goes first
    for u in ("admin", "alice", "bob"):
        role = "ADMIN" if u == "admin" else "USER"
        r = call(base, "POST", "/api/v1/users",
                 body={"username": u, "password": USERS[u], "role": role})  # fmt: skip
        step(f"create user {u}", r)
        _need(r, f"create user {u}")
    tok = {u: sign_in(base, u, USERS[u]) for u in USERS}
    if public_access:
        set_public_access(base, tok["admin"], log)

    memos: dict[str, str] = {}
    atts: dict[str, dict[str, str]] = {}
    for key, (content, vis) in MEMOS.items():
        owner = "bob" if key == "bob_public" else "alice"
        fname = f"{key}.png"
        a = _need(
            call(base, "POST", "/api/v1/attachments", token=tok[owner],
                 body={"filename": fname, "type": "image/png", "content": PNG_B64}),
            f"attachment {key}",
        )  # fmt: skip
        m = _need(
            call(base, "POST", "/api/v1/memos", token=tok[owner],
                 body={"content": content, "visibility": vis,
                       "attachments": [{"name": a["name"]}]}),
            f"memo {key}",
        )  # fmt: skip
        memos[key] = m["name"]
        atts[key] = {"name": a["name"], "filename": fname}

    comments: dict[str, str] = {}
    for key in ("public", "protected"):
        r = call(base, "POST", f"/api/v1/{memos[key]}/comments", token=tok["bob"],
                 body={"content": f"bob comment on {key}", "visibility": "PUBLIC"})  # fmt: skip
        step(f"bob comment on {key}", r)
        comments[f"bob_{key}"] = _need(r, f"comment {key}")["name"]
    r = call(base, "POST", f"/api/v1/{memos['private']}/comments", token=tok["alice"],
             body={"content": "alice comment on private", "visibility": "PRIVATE"})  # fmt: skip
    step("alice comment on private", r)
    comments["alice_private"] = _need(r, "comment private")["name"]

    shares: dict[str, str] = {}
    for key, mk in (("private", "private"), ("flip", "flip"), ("gone", "gone"),
                    ("protected", "protected"), ("revoked", "private")):  # fmt: skip
        r = call(base, "POST", f"/api/v1/{memos[mk]}/shares", token=tok["alice"], body={})
        step(f"share {key} on {mk}", r)
        shares[key] = _need(r, f"share {key}")["name"]

    return {
        "base": base, "users": list(USERS), "memos": memos, "attachments": atts,
        "comments": comments, "shares": shares, "log": log,
    }  # fmt: skip


def token_of(share_name: str) -> str:
    return share_name.rsplit("/", 1)[-1]
