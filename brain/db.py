from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "brain.db"

NODE_TYPES = ("Feature", "Entity", "Source", "Release", "Procedure", "Correction")

SCHEMA = """
CREATE TABLE IF NOT EXISTS node (
  id TEXT PRIMARY KEY,
  type TEXT NOT NULL,
  name TEXT,
  attrs TEXT
);
CREATE INDEX IF NOT EXISTS node_type ON node(type);
CREATE TABLE IF NOT EXISTS fact (
  id INTEGER PRIMARY KEY,
  subj TEXT NOT NULL,
  pred TEXT NOT NULL,
  obj TEXT NOT NULL,
  confidence REAL,
  valid_from TEXT,
  valid_to TEXT,
  status TEXT,
  created_by TEXT
);
CREATE TABLE IF NOT EXISTS fact_evidence (
  fact_id INTEGER NOT NULL REFERENCES fact(id),
  source_id TEXT NOT NULL,
  span TEXT
);
-- audit of brain/canon.py: every absorbed fact id, the fact that survived it, and the class
CREATE TABLE IF NOT EXISTS fact_merge (
  old_id INTEGER NOT NULL,
  new_id INTEGER NOT NULL,
  class_note TEXT
);
-- groups canon has already put through the model, so a rerun does not ask again
CREATE TABLE IF NOT EXISTS canon_group (
  release TEXT NOT NULL,
  subj TEXT NOT NULL,
  pred TEXT NOT NULL,
  sig TEXT NOT NULL,
  PRIMARY KEY (release, subj, pred, sig)
);
CREATE TABLE IF NOT EXISTS probe (
  id INTEGER PRIMARY KEY,
  question_sig TEXT,
  release TEXT,
  sources_checked TEXT,
  result TEXT,
  at TEXT
);
CREATE TABLE IF NOT EXISTS conflict (
  fact_a INTEGER,
  fact_b INTEGER,
  rule_applied TEXT,
  winner INTEGER,
  note TEXT,
  release TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS text_fts USING fts5(
  source_id UNINDEXED, release UNINDEXED, kind UNINDEXED, path UNINDEXED, title, text
);
CREATE TABLE IF NOT EXISTS image (
  id INTEGER PRIMARY KEY,
  source_id TEXT,
  route TEXT,
  role TEXT,
  release TEXT,
  caption TEXT,
  dom_hash TEXT,
  path TEXT
);
-- what an incremental update did that the rows alone cannot show (D8), summed over reruns
CREATE TABLE IF NOT EXISTS update_log (
  release TEXT NOT NULL,
  key TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (release, key)
);
-- release-independent identity of a source and the hash of its text in each release (D7)
CREATE TABLE IF NOT EXISTS source_version (
  source_key TEXT NOT NULL,
  release TEXT NOT NULL,
  node_id TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  PRIMARY KEY (source_key, release)
);
CREATE INDEX IF NOT EXISTS source_version_node ON source_version(node_id);
"""


def load_yaml(name: str) -> dict[str, Any]:
    return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8"))


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(str(path or DEFAULT_DB))
    con.executescript(SCHEMA)
    _add_conflict_release(con)
    seed_releases(con)
    return con


def _add_conflict_release(con: sqlite3.Connection) -> None:
    """Conflicts became per release (D8). Every row from before that is an R1 row."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(conflict)")}
    if "release" not in cols:
        con.execute("ALTER TABLE conflict ADD COLUMN release TEXT")
        con.execute("UPDATE conflict SET release = 'R1'")
        con.commit()


def seed_releases(con: sqlite3.Connection) -> None:
    for rid, r in load_yaml("releases.yaml").items():
        con.execute(
            "INSERT OR REPLACE INTO node(id, type, name, attrs) VALUES (?, 'Release', ?, ?)",
            (rid, r["tag"], json.dumps({k: str(v) for k, v in r.items()})),
        )
    con.commit()


def clear_kind(con: sqlite3.Connection, release: str, kind: str) -> None:
    """Delete-and-reinsert keeps reruns idempotent."""
    from brain import versions

    versions.clear(con, release, (kind,))  # reads the nodes, so it goes first
    con.execute("DELETE FROM text_fts WHERE release = ? AND kind = ?", (release, kind))
    con.execute(
        "DELETE FROM node WHERE type = 'Source' AND json_extract(attrs, '$.release') = ? "
        "AND json_extract(attrs, '$.kind') = ?",
        (release, kind),
    )


def add_source(
    con: sqlite3.Connection,
    *,
    source_id: str,
    release: str,
    kind: str,
    path: str,
    title: str,
    text: str,
    attrs: dict[str, Any] | None = None,
) -> None:
    a = {"release": release, "kind": kind, "path": path, **(attrs or {})}
    con.execute(
        "INSERT OR REPLACE INTO node(id, type, name, attrs) VALUES (?, 'Source', ?, ?)",
        (source_id, title, json.dumps(a)),
    )
    con.execute(
        "INSERT INTO text_fts(source_id, release, kind, path, title, text) VALUES (?,?,?,?,?,?)",
        (source_id, release, kind, path, title, text),
    )
    from brain import versions

    versions.record(con, sid=source_id, kind=kind, release=release, attrs=a, text=text)
