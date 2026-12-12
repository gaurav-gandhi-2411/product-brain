from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import UTC, datetime
from typing import Any

from brain import versions
from brain.db import add_source

EXCERPT_MAX = 300
# Build-time crawl observations are source type ui. The prefix live: and kind live_observation
# stay reserved for query-time investigations.
OBS_PREFIX = "ui"
# a screenshot is already named like this probe label, so the http observation gets a suffix
COLLIDING_LABELS = frozenset({"rss_explore"})
COLLISION_SUFFIX = "~http"


def obs_id(release: str, mode: str, actor: str, label: str) -> str:
    """Id of a build-time observation. Shared by the writer and every reader of these ids."""
    suffix = COLLISION_SUFFIX if label in COLLIDING_LABELS else ""
    return f"{OBS_PREFIX}:{release}:{mode}:{actor}:{label}{suffix}"


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def excerpt(text: str, n: int = EXCERPT_MAX) -> str:
    return re.sub(r"\s+", " ", text).strip()[:n]


def make_obs(
    *, release: str, mode: str, actor: str, label: str, request: str, status: int,
    body: str, at: str | None = None,
) -> dict[str, Any]:  # fmt: skip
    """Structured observation. The id is stable across reruns so evidence links survive."""
    return {
        "id": obs_id(release, mode, actor, label),
        "release": release,
        "mode": mode,
        "actor": actor,
        "request": request,
        "status": status,
        "body_excerpt": excerpt(body),
        "at": at or now_iso(),
    }


def normalise_dom_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def dom_hash(text: str) -> str:
    """Hash of whitespace- and case-normalised visible text, relative times removed first.

    R1 rows were hashed before the time strings were stripped, so their dom_hash moves between
    runs; the delta compares source_version hashes instead.
    """
    return hashlib.sha256(
        normalise_dom_text(versions.normalise_ui(text)).encode("utf-8")
    ).hexdigest()


def caption(title: str, heading: str, role: str, route: str) -> str:
    """Deterministic caption, no model involved."""
    parts = [f"{role} at {route}", f"title: {title or 'none'}", f"heading: {heading or 'none'}"]
    return "; ".join(parts)


def clear_live(con: sqlite3.Connection, release: str) -> None:
    """Remove everything the live stage owns for a release so reruns do not stack."""
    versions.clear(con, release, ("ui", "screenshot"))
    con.execute(
        "DELETE FROM text_fts WHERE release = ? AND kind = 'ui'",
        (release,),
    )
    # query-time live_observation rows are not this stage's to delete
    con.execute(
        "DELETE FROM node WHERE type = 'Source' AND json_extract(attrs, '$.release') = ? "
        "AND json_extract(attrs, '$.kind') IN ('ui', 'screenshot')",
        (release,),
    )
    con.execute("DELETE FROM image WHERE release = ?", (release,))
    con.execute("DELETE FROM probe WHERE release = ? AND question_sig LIKE 'live:%'", (release,))


def insert_observation(con: sqlite3.Connection, o: dict[str, Any]) -> None:
    text = f"{o['request']} as {o['actor']} ({o['mode']}) -> {o['status']}\n{o['body_excerpt']}"
    add_source(
        con, source_id=o["id"], release=o["release"], kind="ui",
        path=o["request"], title=f"{o['mode']}/{o['actor']}: {o['request']} -> {o['status']}",
        text=text, attrs={k: o[k] for k in ("mode", "actor", "status", "at")},
    )  # fmt: skip


def insert_screenshot(con: sqlite3.Connection, s: dict[str, Any]) -> None:
    """s needs: id, release, mode, role, route, caption, dom_hash, path, dom_text, at."""
    add_source(
        con, source_id=s["id"], release=s["release"], kind="screenshot", path=s["path"],
        title=s["caption"], text=s["dom_text"],
        attrs={"mode": s["mode"], "role": s["role"], "route": s["route"], "at": s["at"]},
    )  # fmt: skip
    # the spec wants ui text under kind='ui' so retrieval can filter on it
    con.execute("UPDATE text_fts SET kind = 'ui' WHERE source_id = ?", (s["id"],))
    con.execute(
        "INSERT INTO image(source_id, route, role, release, caption, dom_hash, path) "
        "VALUES (?,?,?,?,?,?,?)",
        (s["id"], s["route"], s["role"], s["release"], s["caption"], s["dom_hash"], s["path"]),
    )


def insert_probe(
    con: sqlite3.Connection, *, release: str, question: str, sources: list[str],
    result: str, at: str | None = None,
) -> None:  # fmt: skip
    """result is one of found, not_found, conflict."""
    if result not in {"found", "not_found", "conflict"}:
        raise ValueError(f"bad probe result {result!r}")
    con.execute(
        "INSERT INTO probe(question_sig, release, sources_checked, result, at) VALUES (?,?,?,?,?)",
        (f"live:{question}", release, json.dumps(sources), result, at or now_iso()),
    )
