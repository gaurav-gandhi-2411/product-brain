from __future__ import annotations

from typing import Any

from brain.live.records import obs_id

DOCS_SHA = "dotcom@4b5df508"


def _find(obs: list[dict[str, Any]], mode: str, actor: str, label: str) -> dict[str, Any] | None:
    want = obs_id("R1", mode, actor, label)
    return next((o for o in obs if o["id"] == want), None)


def _shot(shots: list[dict[str, Any]], mode: str, role: str, name: str) -> dict[str, Any] | None:
    want = f"ui:R1:{mode}:{role}:{name}"
    return next((s for s in shots if s["id"] == want), None)


def _ids(*xs: dict[str, Any] | None) -> list[str]:
    return [x["id"] for x in xs if x]


def detect(
    release: str, obs: list[dict[str, Any]], shots: list[dict[str, Any]],
    probes: list[dict[str, Any]],
) -> list[dict[str, Any]]:  # fmt: skip
    """Rule-based doc-vs-app checks. Each rule quotes the doc and tests what I observed.

    Only fires when the evidence is there, so a missing capture never counts as a conflict.
    """
    out: list[dict[str, Any]] = []

    def add(cid: str, sev: str, doc: str, line: int, quote: str, observed: str,
            evidence: list[str]) -> None:  # fmt: skip
        out.append({
            "id": cid, "severity": sev, "release": release, "docs_snapshot": DOCS_SHA,
            "doc": doc, "line": line, "quote": quote, "observed": observed,
            "evidence": evidence,
            "probe": {"question": f"doc conflict {cid}: {doc}:{line}", "sources": evidence,
                      "result": "conflict"},
        })  # fmt: skip

    # 1. a switch the docs promise and the app does not have
    nop = next(
        (
            p
            for p in probes
            if p["question"] == "admin setting to disable public visibility (pub)"
            and p["result"] == "not_found"
        ),
        None,
    )
    mr = _find(obs, "pub", "guest", "instance_setting_memo_related")
    if nop and mr:
        ev = nop["sources"] + [mr["id"]]
        observed = (
            "No such control in admin Settings (System, Member, Memo, Preferences, "
            "Storage). MEMO_RELATED setting has only: " + mr["body_excerpt"][:160]
        )
        for doc, line, quote in (
            ("faq.mdx", 32, "You can also disable `PUBLIC` memo visibility in instance settings."),
            (
                "usage/sharing.mdx", 42,
                "disable public memos entirely (Admin → Instance Settings) if your instance is private",
            ),
            (
                "configuration/security.mdx", 24,
                "disable public memo visibility if you do not want any public content",
            ),
        ):  # fmt: skip
            add(f"C1:{doc}", "high", doc, line, quote, observed, ev)

    # 2. registration default
    a, b = (_find(obs, m, "guest", "signup_anonymous") for m in ("pub", "priv"))
    g = _find(obs, "priv", "guest", "instance_setting_general")
    if (
        a
        and b
        and g
        and a["status"] == 200
        and b["status"] == 200
        and ('"disallowUserRegistration":false' in g["body_excerpt"].replace(" ", ""))
    ):
        add("C2", "medium", "getting-started.mdx", 54,
            "decide whether user registration should remain disabled or be opened later",
            "On a fresh instance in both modes, disallowUserRegistration is false and an "
            "anonymous POST /api/v1/users returned 200 and created an account. Registration "
            "starts open, so there is nothing that 'remains' disabled.",
            _ids(a, b, g))  # fmt: skip

    # 3. attachments on a share page
    f = _find(obs, "pub", "guest", "ui_share_private_files")
    ok = _find(obs, "pub", "guest", "file_private_with_own_share")
    if f and ok and f["status"] != 200 and ok["status"] == 200:
        add("C3", "high", "usage/sharing.mdx", 23,
            "A share link resolves without sign-in, even for memos that are not `PUBLIC`, and "
            "signs attachment URLs so images and files load for anonymous viewers.",
            "The share page itself loads, but the browser's /file/ requests on it got: "
            + f["body_excerpt"][:160] + ". The same file with ?share_token= answers 200, so the "
            "page does not attach the token.", _ids(f, ok))  # fmt: skip

    # 4. share token and comments
    s = _shot(shots, "pub", "guest", "share_private")
    if s and "comment on private" in s["dom_text"]:
        add(
            "C4",
            "high",
            "usage/sharing.mdx",
            24,
            "It does not expose the surrounding parent memo, comments, or relation graph.",
            "The guest share page text contains the private memo's comment.",
            [s["id"]],
        )

    # 5. admin and private memos
    d = _find(obs, "pub", "admin", "get_memo_private")
    m = _find(obs, "pub", "admin", "read_own_minted_share")
    if d and m and d["status"] == 403 and m["status"] == 200:
        add("C5", "medium", "usage/sharing.mdx", 12, "`PRIVATE`: only you can read the memo",
            "An admin gets 403 reading alice's private memo, but can mint a share link on it "
            "(docs allow admins to manage shares) and then read it with that link: 200.",
            _ids(d, _find(obs, "pub", "admin", "share_on_alice_private"), m))  # fmt: skip

    # 6. naming drift, low value but cheap to state
    sh = _shot(shots, "pub", "alice", "share_image_dialog")
    if sh and "share as image" in sh["dom_text"].lower():
        add("C6", "low", "usage/sharing.mdx", 31, "The same **Share** section offers **Open image**",
            "The control is an icon button named 'Share as image'; there is no 'Share' section "
            "or 'Open image' label.", [sh["id"]])  # fmt: skip

    return out
