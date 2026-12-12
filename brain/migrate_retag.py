from __future__ import annotations

import json
import re
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from brain.db import DEFAULT_DB, ROOT, connect
from brain.live.records import COLLISION_SUFFIX
from brain.redact import mask

RAW = ROOT / "data" / "raw"
RULE_RENAMES = {
    "does: live > test > code > docs > issue": "does: live > ui > test > code > docs > issue",
    "doc-vs-app: live observation beats docs": "doc-vs-app: ui observation beats docs",
}


def backup(db_path: Path) -> Path:
    """Copy the db next to itself. Never deleted by this module."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dst = db_path.with_name(f"{db_path.name}.bak-{stamp}")
    src = sqlite3.connect(str(db_path))
    out = sqlite3.connect(str(dst))
    with out:
        src.backup(out)
    src.close()
    out.close()
    return dst


def plan_renames(con: sqlite3.Connection, release: str) -> dict[str, str]:
    """old id -> new id for build-time observations still tagged as live_observation."""
    old_ids = [
        r[0]
        for r in con.execute(
            "SELECT id FROM node WHERE type = 'Source' AND json_extract(attrs, '$.kind') = "
            "'live_observation' AND json_extract(attrs, '$.release') = ? ORDER BY id", (release,)
        )
        if r[0].startswith(f"live:{release}:")
    ]  # fmt: skip
    taken = {r[0] for r in con.execute("SELECT id FROM node")} - set(old_ids)
    out: dict[str, str] = {}
    for oid in old_ids:
        new = "ui:" + oid[len("live:") :]
        if new in taken:
            new += COLLISION_SUFFIX
        taken.add(new)
        out[oid] = new
    return out


def _map_text(text: str | None, ren: dict[str, str]) -> str | None:
    if not text:
        return text
    out = re.sub(r"live:R\d+:[A-Za-z0-9_:~.\-]+", lambda m: ren.get(m.group(0), m.group(0)), text)
    return out.replace("['live']", "['ui']")


def _rewrite_raw(release: str, ren: dict[str, str]) -> list[str]:
    """The conflict importer reads evidence ids from raw json, so those follow the rename."""
    done = []
    for name in (f"doc_conflicts_{release}.json", f"obs_{release}.json"):
        p = RAW / name
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        new = re.sub(
            r"live:R\d+:[A-Za-z0-9_:~.\-]+", lambda m: ren.get(m.group(0), m.group(0)), text
        )
        if new != text:
            shutil.copyfile(p, p.with_name(p.name + ".pre-retag"))
            p.write_text(new, encoding="utf-8")
            done.append(name)
    return done


def retag(con: sqlite3.Connection, release: str, rewrite_raw: bool = True) -> dict[str, Any]:
    ren = plan_renames(con, release)
    new_ids = set(ren.values())
    stats: dict[str, Any] = {
        "nodes_renamed": len(ren), "collisions_suffixed": [v for v in ren.values()
                                                            if v.endswith(COLLISION_SUFFIX)],
    }  # fmt: skip
    for old, new in ren.items():
        con.execute(
            "UPDATE node SET id = ?, attrs = json_set(attrs, '$.kind', 'ui') WHERE id = ?",
            (new, old),
        )
        con.execute(
            "UPDATE text_fts SET source_id = ?, kind = 'ui' WHERE source_id = ?", (new, old)
        )
        con.execute("UPDATE fact_evidence SET source_id = ? WHERE source_id = ?", (new, old))
        con.execute("UPDATE image SET source_id = ? WHERE source_id = ?", (new, old))
    probes = 0
    for pid, srcs in con.execute(
        "SELECT id, sources_checked FROM probe WHERE release = ?", (release,)
    ).fetchall():  # fmt: skip
        mapped = [ren.get(s, s) for s in json.loads(srcs)]
        if mapped != json.loads(srcs):
            con.execute("UPDATE probe SET sources_checked = ? WHERE id = ?",
                        (json.dumps(mapped), pid))  # fmt: skip
            probes += 1
    notes = rules = 0
    for rowid, note, rule in con.execute(
        "SELECT rowid, note, rule_applied FROM conflict"
    ).fetchall():
        n2, r2 = _map_text(note, ren), RULE_RENAMES.get(rule, rule)
        if (n2, r2) != (note, rule):
            con.execute("UPDATE conflict SET note = ?, rule_applied = ? WHERE rowid = ?",
                        (n2, r2, rowid))  # fmt: skip
            notes += n2 != note
            rules += r2 != rule
    # a live fact only counts as crawl-derived when everything it cites is now a ui source
    facts = 0
    for (fid,) in con.execute(
        "SELECT id FROM fact WHERE created_by = 'live' AND valid_from = ?", (release,)
    ).fetchall():  # fmt: skip
        srcs = [r[0] for r in con.execute(
            "SELECT source_id FROM fact_evidence WHERE fact_id = ?", (fid,))]  # fmt: skip
        if srcs and all(s in new_ids or s.startswith("ui:") for s in srcs):
            con.execute("UPDATE fact SET created_by = 'ingest' WHERE id = ?", (fid,))
            facts += 1
    con.commit()
    stats |= {"facts_retagged": facts, "probes_updated": probes, "conflict_notes": notes,
              "conflict_rules": rules}  # fmt: skip
    if rewrite_raw:
        stats["raw_files_rewritten"] = _rewrite_raw(release, ren)
    return stats


def integrity(con: sqlite3.Connection) -> dict[str, Any]:

    def one(q: str) -> int:
        return int(con.execute(q).fetchone()[0])

    return {
        "live_observation_nodes": one(
            "SELECT COUNT(*) FROM node WHERE json_extract(attrs, '$.kind') = 'live_observation'"
        ),
        "live_observation_fts_rows": one("SELECT COUNT(*) FROM text_fts WHERE kind = 'live_observation'"),
        "created_by_live_facts": one("SELECT COUNT(*) FROM fact WHERE created_by = 'live'"),
        "dangling_evidence": one(
            "SELECT COUNT(*) FROM fact_evidence e WHERE NOT EXISTS "
            "(SELECT 1 FROM node n WHERE n.id = e.source_id)"
        ),
        "live_prefixed_evidence": one(
            "SELECT COUNT(*) FROM fact_evidence WHERE source_id LIKE 'live:%'"
        ),
        "fts_rows_without_node": one(
            "SELECT COUNT(*) FROM text_fts t WHERE NOT EXISTS "
            "(SELECT 1 FROM node n WHERE n.id = t.source_id)"
        ),
        "probes_still_citing_live": one("SELECT COUNT(*) FROM probe WHERE sources_checked LIKE '%live:%'"),
    }  # fmt: skip


def run(release: str, db_path: str | None = None) -> dict[str, Any]:
    path = Path(db_path) if db_path else DEFAULT_DB
    con = connect(path)
    pending = plan_renames(con, release) or con.execute(
        "SELECT 1 FROM fact WHERE created_by = 'live' LIMIT 1"
    ).fetchone()  # fmt: skip
    bak = backup(path) if pending else None
    stats = retag(con, release)
    out = {"backup": bak.name if bak else None, **stats, "integrity": integrity(con)}
    con.close()
    print(mask(json.dumps(out, indent=1)))
    return out
