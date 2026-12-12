from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from typing import Any

from brain import slice as sl

# the app prints "14 minutes ago", "in 5 seconds", "just now"; they change between runs
_UNIT = r"(?:an?|\d+)\s+(?:second|minute|hour|day|week|month|year)s?"
# "in 7 days" alone is also doc prose, so a bare "N days" is left alone
_REL_TIME = re.compile(rf"(?i)\b(?:just now|in\s+{_UNIT}|{_UNIT}\s+ago)\b")
_STATE_AT = re.compile(r"state at R\d+:")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?")
_WS = re.compile(r"\s+")
UI_KINDS = ("ui", "screenshot")


# ids are random per container, so the same label never has the same memo or share id twice
_RES_ID = re.compile(r"(?i)\b(memos|attachments|shares|invitations)/[A-Za-z0-9_-]{8,}")
_TOKEN_Q = re.compile(r"(?i)share_token=[A-Za-z0-9_-]+")
# R1 printed JSON as `"a":1, "b":2`, R2 as `"a":1,"b":2`; the stored excerpts are cut at 300
# characters, so observations compare their first OBS_CHARS characters without any whitespace
OBS_CHARS = 240


def normalise_ui(text: str) -> str:
    """Strip what differs between two runs of the same page: times and random ids."""
    text = _ISO.sub("<time>", text)
    text = _REL_TIME.sub("<ago>", text)
    text = _TOKEN_Q.sub("share_token=<t>", text)
    return _RES_ID.sub(r"\1/<id>", text)


def content_hash(text: str, kind: str = "") -> str:
    """sha256 of whitespace-normalised text. ui kinds also lose times and random ids first."""
    if kind in UI_KINDS:
        text = normalise_ui(text)
    elif kind in ("issue", "pr"):
        text = _STATE_AT.sub("state at release:", text)  # the label names the release
    if kind == "ui":
        flat = _WS.sub("", text)[:OBS_CHARS]
        return hashlib.sha256(flat.encode("utf-8")).hexdigest()
    return hashlib.sha256(_WS.sub(" ", text).strip().encode("utf-8")).hexdigest()


def _strip_release(sid: str, release: str) -> str:
    return sid.replace(f":{release}:", ":", 1)


def source_key(sid: str, kind: str, release: str, attrs: dict[str, Any]) -> str:
    """Release-independent identity of a source. Paths use their R1 name."""
    path = str(attrs.get("path", ""))
    if kind == "doc":
        page = sl.to_canon(release, path)
        return f"doc:{page}#{sid.rsplit('#', 1)[-1]}"
    if kind in ("code", "test"):
        return f"{kind}:{sl.to_canon(release, path)}#{attrs.get('symbol', '')}"
    if kind in ("issue", "pr"):
        return f"{kind}:#{path.lstrip('#')}"
    if kind == "screenshot":
        return "shot:" + _strip_release(sid, release).removeprefix("ui:")
    return _strip_release(sid, release)  # ui observations: ui:<mode>:<actor>:<label>


def record(
    con: sqlite3.Connection, *, sid: str, kind: str, release: str, attrs: dict[str, Any],
    text: str,
) -> None:  # fmt: skip
    con.execute(
        "INSERT OR REPLACE INTO source_version(source_key, release, node_id, content_hash) "
        "VALUES (?,?,?,?)",
        (source_key(sid, kind, release, attrs), release, sid, content_hash(text, kind)),
    )


def clear(con: sqlite3.Connection, release: str, kinds: tuple[str, ...]) -> None:
    """Drop version rows of a release's sources of these kinds; call before deleting the nodes."""
    marks = ",".join("?" * len(kinds))
    con.execute(
        "DELETE FROM source_version WHERE release = ? AND node_id IN (SELECT id FROM node "
        "WHERE type = 'Source' AND json_extract(attrs, '$.release') = ? "
        f"AND json_extract(attrs, '$.kind') IN ({marks}))",
        (release, release, *kinds),
    )


def backfill(con: sqlite3.Connection, release: str) -> int:
    """Rebuild one release's rows from the nodes already in the db. Idempotent."""
    con.execute("DELETE FROM source_version WHERE release = ?", (release,))
    rows = con.execute(
        "SELECT n.id, n.attrs, (SELECT f.text FROM text_fts f WHERE f.source_id = n.id "
        "AND f.release = ? LIMIT 1) FROM node n WHERE n.type = 'Source' "
        "AND json_extract(n.attrs, '$.release') = ?",
        (release, release),
    ).fetchall()
    n = 0
    for sid, attrs_json, text in rows:
        attrs = json.loads(attrs_json)
        if text is None or attrs.get("kind") not in KINDS:
            continue
        record(con, sid=sid, kind=attrs["kind"], release=release, attrs=attrs, text=text)
        n += 1
    con.commit()
    return n


KINDS = ("doc", "code", "test", "issue", "pr", "ui", "screenshot")
