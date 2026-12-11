from __future__ import annotations

import argparse
import time

from brain import db
from brain.ingest import code, docs, issues, tests

STAGES = {"docs": docs, "code": code, "tests": tests, "issues": issues}


def build(
    release: str, stage: str, db_path: str | None = None, with_live: bool = False,
    keep: bool = False,
) -> dict[str, object]:  # fmt: skip
    con = db.connect(db_path)
    # live needs docker, so it only runs when asked for
    names = list(STAGES) if stage == "all" else ([] if stage == "live" else [stage])
    out: dict[str, object] = {}
    for name in names:
        t0 = time.time()
        counts = STAGES[name].run(con, release)
        out[name] = {**counts, "wall_s": round(time.time() - t0, 1)}
        print(f"{name}: {out[name]}")
    if stage == "live" or (stage == "all" and with_live):
        from brain.live import run as live_run

        out["live"] = live_run.run(con, release, keep=keep)
        print(f"live: {out['live']}")
    con.close()
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="brain")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="deterministic ingest for one release")
    b.add_argument("--release", default="R1")
    b.add_argument("--stage", choices=[*STAGES, "live", "all"], default="all")
    b.add_argument("--db", default=None)
    b.add_argument("--with-live", action="store_true", help="include the docker live stage in all")
    b.add_argument("--keep", action="store_true", help="leave pbl- containers running")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        build(args.release, args.stage, args.db, args.with_live, args.keep)


if __name__ == "__main__":
    main()
