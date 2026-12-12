from __future__ import annotations

import json
import sqlite3
from typing import Any

from brain.extract import Draft, insert_draft
from brain.live.records import obs_id
from brain.ontology import norm_entity, norm_obj
from brain.redact import mask

YN = "{yn}"
# (actor, label, subj, pred, obj, expected_status). obj holds {yn} when 200 means yes and any
# 4xx means no, and expected_status is then None. Otherwise the rule only fires on that status.
Rule = tuple[str, str, str, str, str, int | None]

RULES: list[Rule] = [
    ("guest", "get_memo_public", "public memo", "visible_to", f"guest: {YN}", None),
    ("guest", "get_memo_protected", "protected memo", "visible_to", f"guest: {YN}", None),
    ("guest", "get_memo_private", "private memo", "visible_to", f"guest: {YN}", None),
    ("bob", "get_memo_public", "public memo", "visible_to", f"signed-in user: {YN}", None),
    ("bob", "get_memo_protected", "protected memo", "visible_to", f"signed-in user: {YN}", None),
    ("bob", "get_memo_private", "private memo", "visible_to", f"non-owner signed-in user: {YN}", None),
    ("admin", "get_memo_protected", "protected memo", "visible_to", f"admin: {YN}", None),
    ("admin", "get_memo_private", "private memo", "visible_to", f"admin: {YN}", None),
    ("alice", "get_memo_private", "private memo", "visible_to", f"memo owner: {YN}", None),
    ("guest", "file_public", "attachment of public memo", "visible_to", f"guest: {YN}", None),
    ("guest", "file_protected", "attachment of protected memo", "visible_to", f"guest: {YN}", None),
    ("guest", "file_private", "attachment of private memo", "visible_to", f"guest: {YN}", None),
    ("bob", "file_protected", "attachment of protected memo", "visible_to", f"signed-in user: {YN}", None),
    ("bob", "file_private", "attachment of private memo", "visible_to", f"non-owner signed-in user: {YN}", None),
    ("alice", "file_private", "attachment of private memo", "visible_to", f"memo owner: {YN}", None),
    ("guest", "list_comments_public", "comments on public memo", "visible_to", f"guest: {YN}", None),
    ("guest", "list_comments_protected", "comments on protected memo", "visible_to", f"guest: {YN}", None),
    ("guest", "list_comments_private", "comments on private memo", "visible_to", f"guest: {YN}", None),
    ("guest", "comment_on_public", "public memo", "can_comment", f"guest: {YN}", None),
    ("bob", "comment_on_private", "private memo", "can_comment", f"non-owner signed-in user: {YN}", None),
    ("guest", "react_on_public", "public memo", "can_react", f"guest: {YN}", None),
    ("guest", "create_share", "public memo", "can_create_share_link", f"guest: {YN}", None),
    ("bob", "create_share_on_alice_memo", "public memo", "can_create_share_link", f"non-owner signed-in user: {YN}", None),
    ("alice", "share_on_public_memo", "public memo", "can_create_share_link", f"memo owner: {YN}", None),
    ("alice", "create_share_expiring", "private memo", "can_create_share_link", f"memo owner: {YN}", None),
    ("admin", "share_on_alice_private", "private memo", "can_create_share_link", f"admin: {YN}", None),
    ("guest", "list_memos", "memo list endpoint", "endpoint_allows_anonymous", YN, None),
    ("guest", "list_users", "user list endpoint", "endpoint_allows_anonymous", YN, None),
    ("guest", "instance_profile", "instance profile endpoint", "endpoint_allows_anonymous", YN, None),
    ("guest", "instance_stats", "instance stats endpoint", "endpoint_allows_anonymous", YN, None),
    ("guest", "instance_setting_storage", "storage setting endpoint", "endpoint_allows_anonymous", YN, None),
    ("guest", "instance_setting_general", "general setting endpoint", "endpoint_allows_anonymous", YN, None),
    ("guest", "instance_setting_memo_related", "memo related setting endpoint", "endpoint_allows_anonymous", YN, None),
    ("guest", "list_shares_private", "memo share list endpoint", "endpoint_allows_anonymous", YN, None),
    ("bob", "list_shares_private", "non-owner signed-in user", "role_can", f"list shares of a private memo: {YN}", None),
    ("admin", "list_shares_private", "admin", "role_can", f"list shares of a private memo: {YN}", None),
    ("guest", "shared_memo_private_valid", "share link", "share_link_exposes", "private memo to guest", 200),
    ("guest", "shared_memo_protected_valid", "share link", "share_link_exposes", "protected memo to guest", 200),
    ("guest", "shared_memo_bad_token", "share link", "grants_access_to", "nothing for an unknown token", 404),
    ("guest", "flip_share_after_back_private", "share link", "token_valid_after_state_change", f"memo set back to private: {YN}", None),
    ("guest", "flip_share_while_protected", "share link", "token_valid_after_state_change", f"memo set to protected: {YN}", None),
    ("guest", "flip_file_with_share_after_back_private", "share link", "token_valid_after_state_change", f"attachment fetch after memo set back to private: {YN}", None),
    ("guest", "revoke_after", "share link", "token_valid_after_state_change", f"link revoked: {YN}", None),
    ("guest", "gone_share_after", "share link", "token_valid_after_state_change", f"memo deleted: {YN}", None),
    ("guest", "expiring_share_before", "share link", "token_valid_after_state_change", f"link not yet expired: {YN}", None),
    ("guest", "expiring_share_after", "share link", "token_valid_after_state_change", f"link expired: {YN}", None),
    ("guest", "expiring_file_after", "share link", "token_valid_after_state_change", f"link expired, attachment fetch: {YN}", None),
    ("guest", "revoke_after", "share link", "share_link_revocable", "yes", 404),
    ("guest", "ui_share_private_files", "share page", "attachment_access_rule", "attachment requests from the share page carry no share_token and get 401 for guest", 401),
    ("guest", "file_private_with_own_share", "share link", "share_link_exposes", "attachment of the shared memo when share_token is sent", 200),
    ("guest", "file_private_thumbnail", "attachment", "attachment_access_rule", "thumbnail request without share_token gets 401 for guest", 401),
    ("guest", "file_private_with_bad_share", "attachment", "attachment_access_rule", "invalid share_token gets 401", 401),
    ("guest", "file_protected_with_private_memo_share", "share link", "share_link_hides", "attachments of other memos", 401),
    ("guest", "signup_anonymous", "instance", "registration_default", "open", 200),
    ("guest", "rss_explore", "public memo", "exposes_via", "rss feed", 200),
]  # fmt: skip

# probe question (without the trailing mode) -> subject that is absent from R1
ABSENT = {
    "instance profile exposes accessMode": "accessmode field in instance profile",
    "spaces api route exists": "spaces api",
    "access mode instance setting": "access mode instance setting",
    "space ui in sidebar or settings": "space ui",
    "admin setting to disable public visibility": "setting to disable public visibility",
}


def first_line(text: str) -> str:
    return mask(text.split("\n", 1)[0])


def _obs(con: sqlite3.Connection, release: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    q = (
        "SELECT n.id, n.attrs, f.text FROM node n JOIN text_fts f ON f.source_id = n.id "
        "WHERE f.release = ? AND f.kind = 'ui' AND json_extract(n.attrs, '$.actor') IS NOT NULL"
    )  # fmt: skip
    for sid, attrs, text in con.execute(q, (release,)):
        a = json.loads(attrs)
        out[sid] = {"id": sid, "mode": a["mode"], "actor": a["actor"], "status": a["status"],
                    "line": first_line(text), "text": mask(text)}  # fmt: skip
    return out


def _line(con: sqlite3.Connection, obs: dict[str, dict[str, Any]], sid: str) -> str:
    """First line of an observation, or the caption of a screenshot source."""
    if sid in obs:
        return str(obs[sid]["line"])
    r = con.execute("SELECT name FROM node WHERE id = ?", (sid,)).fetchone()
    return mask(r[0]) if r and r[0] else ""


def _qual(subj: str, mode: str) -> str:
    # public mode is the default reading, private mode facts carry a qualifier
    return norm_entity(subj + (" in private mode" if mode == "priv" else ""))


def _add(by: dict[tuple[str, str, str], Draft], subj: str, pred: str, obj: str,
         ev: list[tuple[str, str]]) -> None:  # fmt: skip
    k = (subj, pred, obj)
    d = by.setdefault(k, Draft(subj, pred, obj))
    for e in ev:
        if e not in d.evidence:
            d.evidence.append(e)


def derive(con: sqlite3.Connection, release: str) -> list[Draft]:
    """Facts from observations and probes with fixed rules. No model involved."""
    obs = _obs(con, release)
    by: dict[tuple[str, str, str], Draft] = {}
    for actor, label, subj, pred, obj_t, expect in RULES:
        for mode in ("pub", "priv"):
            o = obs.get(obs_id(release, mode, actor, label))
            if o is None:
                continue
            st = o["status"]
            if expect is None:
                yn = "yes" if st == 200 else "no" if st in (401, 403, 404) else None
                if yn is None:
                    continue
                obj = obj_t.replace(YN, yn)
            elif st == expect:
                obj = obj_t
            else:
                continue
            _add(by, _qual(subj, mode), pred, norm_obj(pred, obj), [(o["id"], o["line"])])
    # rss is served in public mode and refused in private mode
    a, b = obs.get(obs_id(release, "pub", "guest", "rss_explore")), obs.get(
        obs_id(release, "priv", "guest", "rss_explore")
    )  # fmt: skip
    if a and b and a["status"] == 200 and b["status"] == 404:
        _add(by, "rss feed", "rss_available_when", "instance url is set",
             [(a["id"], a["line"]), (b["id"], b["line"])])  # fmt: skip
    pa = obs.get(obs_id(release, "pub", "guest", "instance_profile"))
    pb = obs.get(obs_id(release, "priv", "guest", "instance_profile"))
    if pa and pb and '"instanceUrl":"http' in pa["text"].replace(" ", "") and (
        '"instanceUrl":"http' not in pb["text"].replace(" ", "")
    ):  # fmt: skip
        _add(by, "instance", "instance_mode_determined_by", "instance url",
             [(pa["id"], pa["line"]), (pb["id"], pb["line"])])  # fmt: skip
    for q, srcs, res in con.execute(
        "SELECT question_sig, sources_checked, result FROM probe "
        "WHERE release = ? AND question_sig LIKE 'live:%' AND result != 'conflict'", (release,)
    ):  # fmt: skip
        question = q[5:]
        mode = "priv" if question.endswith("(priv)") else "pub"
        base = question.rsplit(" (", 1)[0]
        ev = [(s, _line(con, obs, s)) for s in json.loads(srcs)]
        ev = [e for e in ev if e[1]]
        if not ev:
            continue
        if res == "not_found" and base in ABSENT:
            _add(by, _qual(ABSENT[base], mode), "not_present_in_release", "yes", ev)
            if base == "admin setting to disable public visibility":
                _add(by, _qual("public", mode), "can_be_disabled_in", "instance settings: no", ev)
        elif res == "found" and base == "user rss feed served":
            _add(by, _qual("public memo", mode), "exposes_via", "user rss feed", ev)
    return list(by.values())


def clear_crawl_facts(con: sqlite3.Connection, release: str) -> int:
    """Crawl facts are created_by ingest like the rest, so tell them apart by evidence: every
    row of theirs is a ui source, while the model never sees a ui chunk."""
    ids = [r[0] for r in con.execute(
        "SELECT f.id FROM fact f WHERE f.valid_from = ? AND f.created_by = 'ingest' "
        "AND EXISTS (SELECT 1 FROM fact_evidence e WHERE e.fact_id = f.id) "
        "AND NOT EXISTS (SELECT 1 FROM fact_evidence e WHERE e.fact_id = f.id "
        "AND e.source_id NOT LIKE 'ui:%')", (release,))]  # fmt: skip
    for i in ids:
        con.execute("DELETE FROM fact_evidence WHERE fact_id = ?", (i,))
        con.execute("DELETE FROM conflict WHERE fact_a = ? OR fact_b = ?", (i, i))
        con.execute("DELETE FROM fact_merge WHERE new_id = ?", (i,))
        con.execute("DELETE FROM fact WHERE id = ?", (i,))
    return len(ids)


def run_live(con: sqlite3.Connection, release: str) -> dict[str, Any]:
    """Run after extract.run_ingest, which clears every ingest fact of the release first."""
    drafts = derive(con, release)
    n_old = clear_crawl_facts(con, release)
    for d in drafts:
        insert_draft(con, d, release, "ingest")
    con.commit()
    return {"facts": len(drafts), "evidence_rows": sum(len(d.evidence) for d in drafts),
            "replaced": n_old}  # fmt: skip
