from __future__ import annotations

import sqlite3
from collections import defaultdict
from functools import lru_cache

from brain.db import load_yaml
from brain.ontology import confidence, source_type

CARRIED_KINDS = ("issue", "pr")


@lru_cache(maxsize=1)
def order() -> list[str]:
    return list(load_yaml("releases.yaml"))


def previous(release: str) -> str | None:
    o = order()
    i = o.index(release)
    return o[i - 1] if i else None


def is_latest(con: sqlite3.Connection, release: str) -> bool:
    """True when no fact starts after this release, so statuses may follow it."""
    later = order()[order().index(release) + 1 :]
    if not later:
        return True
    marks = ",".join("?" * len(later))
    n = con.execute(f"SELECT COUNT(*) FROM fact WHERE valid_from IN ({marks})", later).fetchone()
    return n[0] == 0


def valid_sql(release: str, alias: str = "") -> tuple[str, list[str]]:
    """SQL condition for facts that hold at a release. valid_to is the last release they hold."""
    o = order()
    i = o.index(release)
    p = f"{alias}." if alias else ""
    upto, from_ = o[: i + 1], o[i:]
    m1, m2 = ",".join("?" * len(upto)), ",".join("?" * len(from_))
    sql = f"({p}valid_from IN ({m1}) AND ({p}valid_to IS NULL OR {p}valid_to IN ({m2})))"
    return sql, [*upto, *from_]


def valid_facts(con: sqlite3.Connection, release: str) -> list[tuple[int, str, str, str]]:
    sql, p = valid_sql(release)
    rows = con.execute(f"SELECT id, subj, pred, obj FROM fact WHERE {sql} ORDER BY id", p)
    return [(int(a), b, c, d) for a, b, c, d in rows]


def alive(con: sqlite3.Connection, release: str) -> set[str]:
    """Source ids that exist at a release: its own nodes, plus issues and PRs from earlier
    releases that this release did not fetch again (they are outside its window, not gone)."""
    o = order()
    i = o.index(release)
    out: set[str] = set()
    rows = con.execute(
        "SELECT id, json_extract(attrs, '$.release'), json_extract(attrs, '$.kind') "
        "FROM node WHERE type = 'Source'"
    ).fetchall()
    here = {k for (k,) in con.execute(
        "SELECT source_key FROM source_version WHERE release = ?", (release,))}  # fmt: skip
    key_of = {nid: k for nid, k in con.execute("SELECT node_id, source_key FROM source_version")}
    for sid, rel, kind in rows:
        carried = rel in o[:i] and kind in CARRIED_KINDS and key_of.get(sid) not in here
        if rel == release or carried:
            out.add(sid)
    return out


def types_at(con: sqlite3.Connection, release: str) -> dict[int, set[str]]:
    """Distinct source types of the evidence that exists at the release, per valid fact."""
    ok = alive(con, release)
    sql, p = valid_sql(release, "f")
    types: dict[int, set[str]] = defaultdict(set)
    for fid, sid in con.execute(
        f"SELECT e.fact_id, e.source_id FROM fact_evidence e JOIN fact f ON f.id = e.fact_id "
        f"WHERE {sql}", p
    ):  # fmt: skip
        if sid in ok:
            types[fid].add(source_type(sid))
    return types


def recompute_confidence(con: sqlite3.Connection, release: str) -> int:
    """Confidence of every fact valid at the release from its evidence at that release."""
    types = types_at(con, release)
    changed = 0
    for fid, ts in types.items():
        c = confidence(sorted(ts))
        old = con.execute("SELECT confidence FROM fact WHERE id = ?", (fid,)).fetchone()[0]
        if old is None or abs(old - c) > 1e-9:
            con.execute("UPDATE fact SET confidence = ? WHERE id = ?", (c, fid))
            changed += 1
    return changed


def type_counts(con: sqlite3.Connection, release: str) -> dict[str, int]:
    types = types_at(con, release)
    n = len(valid_facts(con, release))
    return {"facts": n, "types_ge2": sum(1 for t in types.values() if len(t) >= 2),
            "types_ge3": sum(1 for t in types.values() if len(t) >= 3)}  # fmt: skip
