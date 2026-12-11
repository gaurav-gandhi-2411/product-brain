from __future__ import annotations

import argparse
import time

from brain import db
from brain.ingest import code, docs, issues, tests

STAGES = {"docs": docs, "code": code, "tests": tests, "issues": issues}


def build(release: str, stage: str, db_path: str | None = None) -> dict[str, object]:
    con = db.connect(db_path)
    names = list(STAGES) if stage == "all" else [stage]
    out: dict[str, object] = {}
    for name in names:
        t0 = time.time()
        counts = STAGES[name].run(con, release)
        out[name] = {**counts, "wall_s": round(time.time() - t0, 1)}
        print(f"{name}: {out[name]}")
    con.close()
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="brain")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="deterministic ingest for one release")
    b.add_argument("--release", default="R1")
    b.add_argument("--stage", choices=[*STAGES, "all"], default="all")
    b.add_argument("--db", default=None)
    args = ap.parse_args(argv)
    if args.cmd == "build":
        build(args.release, args.stage, args.db)


if __name__ == "__main__":
    main()
