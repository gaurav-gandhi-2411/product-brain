"""Write a sanitised copy of brain.db that is safe to commit.

Usage: python scripts/export_public_db.py [--src brain.db] [--dst data/brain_public.db]

The source is only read (sqlite backup API, safe while evals run). Every text column goes
through brain.redact.mask, text_fts is rebuilt from masked text, derived search tables are
dropped (the agent recreates them on first use), and the copy is vacuumed. The destination is
written only if a scan over every text value finds nothing mask would still change.
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from brain.redact import mask  # noqa: E402

# built at query time from the tables above; they would carry unmasked copies of the text
DERIVED = ("fact_fts", "source_fts")


def _tables(con: sqlite3.Connection) -> list[str]:
    virt = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE sql LIKE 'CREATE VIRTUAL%'")}
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    shadow = tuple(v + "_" for v in virt)
    return [n for n in names if n not in virt and not n.startswith(shadow)]


def mask_tables(con: sqlite3.Connection) -> int:
    """Mask every TEXT column of every plain table. Returns the number of changed cells."""
    changed = 0
    for t in _tables(con):
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")') if "CHAR" in (r[2] or "").upper()
                or "TEXT" in (r[2] or "").upper()]
        for c in cols:
            rows = con.execute(f'SELECT rowid, "{c}" FROM "{t}" WHERE "{c}" IS NOT NULL').fetchall()
            for rid, v in rows:
                if isinstance(v, str):
                    m = mask(v)
                    if m != v:
                        con.execute(f'UPDATE "{t}" SET "{c}" = ? WHERE rowid = ?', (m, rid))
                        changed += 1
    return changed


def rebuild_text_fts(con: sqlite3.Connection) -> None:
    rows = con.execute("SELECT source_id, release, kind, path, title, text FROM text_fts").fetchall()
    con.execute("DELETE FROM text_fts")
    for r in rows:
        con.execute(
            "INSERT INTO text_fts(source_id, release, kind, path, title, text) VALUES (?,?,?,?,?,?)",
            tuple(mask(x) if isinstance(x, str) else x for x in r),
        )
    con.execute("INSERT INTO text_fts(text_fts) VALUES ('optimize')")


def scan(con: sqlite3.Connection) -> int:
    """Count text values (plain tables and text_fts) that mask would still change."""
    bad = 0
    for t in [*_tables(con), "text_fts"]:
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
        for row in con.execute(f'SELECT * FROM "{t}"'):
            for v in row:
                if isinstance(v, str) and mask(v) != v:
                    bad += 1
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "brain.db"))
    ap.add_argument("--dst", default=str(ROOT / "data" / "brain_public.db"))
    args = ap.parse_args()
    tmpdir = tempfile.mkdtemp(prefix="brain_pub_")
    tmp = Path(tmpdir) / "copy.db"
    src = sqlite3.connect(f"file:{Path(args.src).as_posix()}?mode=ro", uri=True)
    con = sqlite3.connect(tmp)
    src.backup(con)
    src.close()
    for d in DERIVED:
        con.execute(f"DROP TABLE IF EXISTS {d}")
    changed = mask_tables(con)
    rebuild_text_fts(con)
    con.commit()
    left = scan(con)
    con.execute("VACUUM")
    con.close()
    print(f"cells changed by mask: {changed}; values still matching after mask: {left}")
    if left:
        print("refusing to write the destination", file=sys.stderr)
        return 1
    dst = Path(args.dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tmp), str(dst))
    print(f"wrote {dst} ({dst.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
