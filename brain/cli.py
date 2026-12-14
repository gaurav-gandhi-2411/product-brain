from __future__ import annotations

import argparse
import contextlib
import hashlib
import sqlite3
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

from brain import db
from brain.ingest import code, docs, issues, tests

STAGES = {"docs": docs, "code": code, "tests": tests, "issues": issues}


def build(
    release: str, stage: str, db_path: str | None = None, with_live: bool = False,
    keep: bool = False,
) -> dict[str, object]:  # fmt: skip
    con = db.connect(db_path)
    # live needs docker and extract needs the model, so both only run when asked for
    names = list(STAGES) if stage == "all" else ([] if stage not in STAGES else [stage])
    out: dict[str, object] = {}
    for name in names:
        t0 = time.time()
        counts = STAGES[name].run(con, release)
        out[name] = {**counts, "wall_s": round(time.time() - t0, 1)}
        print(f"{name}: {out[name]}")
    # order for facts: extract (model facts, then crawl facts) -> canon -> conflicts
    if stage in ("extract", "facts"):
        from brain import extract, livefacts

        # ingest clears all of the release's ingest facts, so the crawl facts go in second
        out["extract"] = extract.run_ingest(con, release)
        print(f"extract: {out['extract']}")
        out["extract_live"] = livefacts.run_live(con, release)
        print(f"extract_live: {out['extract_live']}")
    if stage in ("canon", "facts"):
        from brain import canon

        out["canon"] = canon.run(con, release)
        print(f"canon: {out['canon']}")
    if stage in ("conflicts", "facts"):
        from brain import conflicts

        out["conflicts"] = conflicts.run(con, release)
        print(f"conflicts: {out['conflicts']}")
    if stage == "live" or (stage == "all" and with_live):
        from brain.live import run as live_run

        out["live"] = live_run.run(con, release, keep=keep)
        print(f"live: {out['live']}")
    con.close()
    return out


@contextlib.contextmanager
def scratch_copy(path: str | Path) -> Iterator[Path]:
    """Yield a temp copy of a sqlite file; the original is only read, never rewritten."""
    with tempfile.TemporaryDirectory(prefix="brain_ask_", ignore_cleanup_errors=True) as d:
        dst = Path(d) / Path(path).name
        src = sqlite3.connect(f"file:{Path(path).resolve().as_posix()}?mode=ro", uri=True)
        con = sqlite3.connect(dst)
        src.backup(con)
        src.close()
        con.close()
        yield dst


PUBLIC_DB = db.ROOT / "data" / "brain_public.db"


def ask_db_plan(db_arg: str | None, learn: bool) -> bool:
    """True when `ask` must work on a temp copy. A db given with --db (the committed public one)
    is never written: connect() and the search-table build both write, so they run on a copy.
    --learn has to write, so it never gets a copy: it writes to brain.db, or to the working copy
    named with --db, and refuses the committed data/brain_public.db."""
    if learn:
        if db_arg is not None and Path(db_arg).resolve() == PUBLIC_DB.resolve():
            raise SystemExit(
                "--learn would write into the committed data/brain_public.db; copy it and pass "
                "the copy with --db, or leave --db out to learn into brain.db"
            )
        return False
    return db_arg is not None and Path(db_arg).resolve() != db.DEFAULT_DB.resolve()


def _ask(args: argparse.Namespace) -> None:
    from brain import agent, learn, retrieve
    from brain.evalrun import OUT_TRACES

    cfg = agent.Config(no_graph=args.no_graph, no_live=args.no_live, no_memory=args.no_memory,
                       entity_anchor=args.entity_anchor)
    use_copy = ask_db_plan(args.db, args.learn)
    learned = ""
    with scratch_copy(args.db) if use_copy else contextlib.nullcontext(args.db) as path:
        retrieve.ensure_fact_fts(path)
        ag = agent.build_agent(cfg, db_path=path, trace_dir=OUT_TRACES / "ask")
        qid = "ask-" + hashlib.sha256(args.question.encode("utf-8")).hexdigest()[:8]
        ans = ag.run(args.question, agent.releases_for_scope(args.release), qid=qid)
        invs = list(ag.r.investigations)
        ag.r.close()
        if args.learn:
            n = learn.learn_live(path or db.DEFAULT_DB, invs, args.question)
            learned = f", learned {n['facts']} facts from {n['sources']} live observations"
    print(ans.rendered)
    print(f"-- {ans.status}, {ans.rounds} retrieval rounds, {ans.calls} model calls, "
          f"{ans.wall_s:.1f} s, trace out/traces/ask/{qid}.jsonl{learned}")  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="brain")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="deterministic ingest for one release")
    b.add_argument("--release", default="R1")
    b.add_argument(
        "--stage",
        choices=[*STAGES, "live", "extract", "canon", "conflicts", "facts", "all"],
        default="all",
        help="facts runs extract, canon and conflicts in that order",
    )
    b.add_argument("--db", default=None)
    b.add_argument("--with-live", action="store_true", help="include the docker live stage in all")
    b.add_argument("--keep", action="store_true", help="leave pbl- containers running")
    sub.add_parser("sandbox-clean", help="remove leftover pbi- investigation containers")
    rt = sub.add_parser("retag", help="move build-time crawl observations from live to ui")
    rt.add_argument("--release", default="R1")
    rt.add_argument("--db", default=None)
    vb = sub.add_parser("backfill-versions", help="rebuild source_version rows from the nodes")
    vb.add_argument("--release", default="R1")
    vb.add_argument("--db", default=None)
    dl = sub.add_parser("delta", help="classify sources between two releases")
    dl.add_argument("--from", dest="frm", default="R1")
    dl.add_argument("--to", default="R2")
    dl.add_argument("--db", default=None)
    up = sub.add_parser("update", help="incremental knowledge update from one release to the next")
    up.add_argument("--from", dest="frm", default="R1")
    up.add_argument("--to", default="R2")
    up.add_argument("--db", default=None)
    rb = sub.add_parser("rebuild-full", help="cost run: full rebuild of one release on a copy")
    rb.add_argument("--db", required=True, help="a throwaway copy, never the real brain.db")
    rb.add_argument("--release", default="R2")
    rb.add_argument("--out", required=True)
    cp = sub.add_parser("compare", help="agreement between the updated db and a full rebuild")
    cp.add_argument("--full", required=True)
    cp.add_argument("--release", default="R2")
    cp.add_argument("--db", default=None)
    cp.add_argument("--out", required=True)
    f = sub.add_parser("facts", help="look up facts by subject")
    f.add_argument("--release", default="R1")
    f.add_argument("--subj", required=True)
    f.add_argument("--db", default=None)
    a = sub.add_parser("ask", help="answer one question from the brain")
    a.add_argument("question")
    a.add_argument("--release", default="R1", help="R1, R2 or R1,R2")
    a.add_argument("--no-graph", action="store_true")
    a.add_argument("--no-live", action="store_true")
    a.add_argument("--no-memory", action="store_true")
    a.add_argument("--entity-anchor", action="store_true",
                   help="match entities in the question and add their facts before planning")
    a.add_argument("--learn", action="store_true",
                   help="keep what a live investigation saw as facts (created_by=live), in "
                        "brain.db or the working copy given with --db, never the public db")  # fmt: skip
    a.add_argument("--db", default=None)
    e = sub.add_parser("eval", help="run the frozen question set through the agent")
    e.add_argument("--release", default="R1", choices=["R1", "R2"])
    e.add_argument("--config", default="full", choices=["full", "no-graph", "no-live", "no-memory"])
    e.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    e.add_argument("--repeats", type=int, default=1)
    e.add_argument("--workers", type=int, default=3)
    e.add_argument("--run-name", default="run")
    e.add_argument("--entity-anchor", action="store_true",
                   help="match entities in the question and add their facts before planning")
    e.add_argument("--learn", action="store_true",
                   help="persist live findings into --db (a working copy) as the run goes")
    e.add_argument("--db", default=None)
    tr = sub.add_parser("triage", help="label the 21 frozen bug reports from the R2 brain")
    tr.add_argument("--db", default=None)
    tr.add_argument("--model", default="sonnet")
    tr.add_argument("--v2", action="store_true",
                    help="doc reserve plus live reproduction, on a temp copy of the db")  # fmt: skip
    tr.add_argument("--only", nargs="*", default=None, help="bug ids, for a partial v2 run")
    tr.add_argument("--v3", action="store_true", help="deterministic rules over brain facts")
    tr.add_argument("--set", default="dev", choices=["dev", "holdout"],
                    help="v3 only: dev is eval/bugs.json, holdout is run once")  # fmt: skip
    co = sub.add_parser("correct", help="replace a wrong fact with a correction")
    co.add_argument("target", help="fact:<id>, or words that find the fact")
    co.add_argument("correction", help="what is true instead")
    co.add_argument("--release", default="R2")
    co.add_argument("--obj", default=None, help="object of the new fact, default the correction")
    co.add_argument("--db", default=None, help="default brain.db, use a copy for demos")
    tg = sub.add_parser("testgen", help="write and run a Playwright test for one feature")
    tg.add_argument("--feature", required=True)
    tg.add_argument("--release", default="R2")
    tg.add_argument("--db", default=None)
    sc = sub.add_parser("score", help="judge the m6 runs blind and write out/results.md")
    sc.add_argument("--force", action="store_true", help="score even if out/m6.log is not done")
    rs = sub.add_parser("rescore", help="claim-level scoring of finished runs, writes out/results_claims.*")
    rs.add_argument("--run", action="append", metavar="LABEL=DIR:RELEASE",
                    help="a run under out/eval (repeatable); default is the five m6 runs")
    rs.add_argument("--baseline", default="full@R2", help="label the ablations are compared with")
    rs.add_argument("--combine", default="full R1+R2=full@R2,full@R1",
                    help="NAME=LABEL,LABEL joined row; 'none' to skip")
    rs.add_argument("--stem", default="results_claims", help="output file stem under out/")
    rs.add_argument("--haiku-workers", type=int, default=3)
    rs.add_argument("--qwen-workers", type=int, default=1)
    rs.add_argument("--method", choices=["v2", "v3"], default="v2",
                    help="v2 is haiku+qwen (default, unchanged); v3 needs `brain calibrate` first")
    rs.add_argument("--llama-workers", type=int, default=1)
    sub.add_parser("calibrate", help="run each judge on eval/calibration_claims.yaml, "
                   "write out/final/judges_v3/calibration.json")
    s = sub.add_parser("stats", help="latency and cost numbers for one finished eval run")
    s.add_argument("run_name")
    args = ap.parse_args(argv)
    if args.cmd == "ask":
        _ask(args)
    elif args.cmd == "eval":
        from brain.evalrun import run_eval

        run_eval(args.release, args.config, args.split, args.repeats, args.workers,
                 args.run_name, args.db, learn=args.learn,
                 entity_anchor=args.entity_anchor)  # fmt: skip
    elif args.cmd == "triage":
        from brain import triage
        from brain.redact import mask

        if args.v3:
            from brain import triage3

            res = triage3.run_set(args.set, src_db=args.db, model=args.model, only=args.only)
            print(mask(f"v3 {args.set} accuracy {res['metrics']['accuracy']} "
                       f"n={res['metrics']['n']} run {res['run']}"))  # fmt: skip
            if not args.only:
                print(triage3.write_report())
            return
        if args.v2:
            from brain import triage2

            res = triage2.run_triage2(src_db=args.db, model=args.model, only=args.only)
            print(mask(f"v2 accuracy {res['metrics']['accuracy']} n={res['metrics']['n']} "
                       f"run {res['run']}"))  # fmt: skip
            return
        res = triage.run_triage(db_path=args.db, model=args.model)
        print(mask(f"accuracy {res['metrics']['accuracy']} n={res['metrics']['n']} "
                   f"run {res['run']}"))  # fmt: skip
    elif args.cmd == "correct":
        import json

        from brain import learn

        try:
            res = learn.correct(args.db or db.DEFAULT_DB, args.target, args.correction, args.release, args.obj)
        except learn.CorrectionError as e:
            raise SystemExit(str(e)) from e
        print(json.dumps(res, indent=1))
    elif args.cmd == "testgen":
        from brain import testgen

        testgen.run_testgen(args.feature, args.release, args.db)
    elif args.cmd == "score":
        from brain import score

        log = score.OUT / "m6.log"
        tail = log.read_text(encoding="utf-8").strip().splitlines()[-1:] if log.exists() else []
        if tail != ["done"] and not args.force:
            raise SystemExit("out/m6.log does not end in 'done'; the runs are still going")
        print(score.score_all(writers=score.default_writers()))
    elif args.cmd == "rescore":
        from brain import claims, score

        specs = score.RUNS
        if args.run:
            specs = []
            for item in args.run:
                lab, _, rest = item.partition("=")
                name, _, rel = rest.rpartition(":")
                if not (lab and name and rel):
                    raise SystemExit(f"--run wants LABEL=DIR:RELEASE, got {item!r}")
                specs.append((lab, name, rel))
        comb_label, comb_parts = None, None
        if args.combine != "none":
            comb_label, _, parts = args.combine.partition("=")
            comb_parts = parts.split(",")
        workers = {"haiku": args.haiku_workers, "qwen": args.qwen_workers,
                   "llama": args.llama_workers}  # fmt: skip
        try:
            if args.method == "v3":
                from brain import claims_v3

                res = claims_v3.rescore_v3(
                    specs, args.baseline, combine_label=comb_label, combine_parts=comb_parts,
                    workers=workers, stem=args.stem, log=claims.main_log,
                )
            else:
                res = claims.rescore(
                    specs, args.baseline, combine_label=comb_label, combine_parts=comb_parts,
                    workers=workers, stem=args.stem, log=claims.main_log,
                )
        except claims.ClaimsFrozenError as e:
            raise SystemExit(str(e)) from e
        print(f"wrote {score.OUT / (args.stem + '.md')} in {res['wall_s']} s")
    elif args.cmd == "calibrate":
        import json

        from brain import claims, claims_v3, judge, score

        qtext = {q["id"]: q["question"] for q in score.load_questions()}
        try:
            rep = claims_v3.run_calibration(judge.JUDGES3, qtext, log=claims.main_log)
        except claims.ClaimsFrozenError as e:
            raise SystemExit(str(e)) from e
        claims_v3.CALIB_REPORT.parent.mkdir(parents=True, exist_ok=True)
        claims_v3.CALIB_REPORT.write_text(json.dumps(rep, indent=1), encoding="utf-8")
        print({j: round(v["accuracy"], 3) for j, v in rep["judges"].items()}, rep["passing"])
    elif args.cmd == "stats":
        import json

        from brain import runstats
        from brain.evalrun import OUT_EVAL

        print(json.dumps(runstats.summarise(OUT_EVAL / args.run_name), indent=1))
    elif args.cmd == "build":
        build(args.release, args.stage, args.db, args.with_live, args.keep)
    elif args.cmd == "sandbox-clean":
        from brain.live import sandbox

        gone = sandbox.clean()
        print(f"removed {len(gone)} container(s): {', '.join(gone) or 'none'}")
    elif args.cmd == "retag":
        from brain import migrate_retag

        migrate_retag.run(args.release, args.db)
    elif args.cmd == "backfill-versions":
        from brain import versions

        con = db.connect(args.db)
        print(f"{args.release}: {versions.backfill(con, args.release)} source_version rows")
        con.close()
    elif args.cmd == "delta":
        from brain import delta

        con = db.connect(args.db)
        for kind, r in delta.run(con, args.frm, args.to).items():
            print(kind, {c: r[c] for c in ("unchanged", "changed", "added", "removed")})
        con.close()
    elif args.cmd == "update":
        import json

        from brain import update
        from brain.redact import mask

        con = db.connect(args.db)
        s = update.run(con, args.frm, args.to)
        con.close()
        for name, p in s["phases"].items():
            print(mask(f"{name}: {p['wall_s']} s, llm {p['llm']['calls']} calls "
                       f"({p['llm']['cache_hits']} cached)"))  # fmt: skip
        print(mask(json.dumps({"counts": s["counts"], "llm_total": s["llm_total"]}, indent=1)))
    elif args.cmd == "rebuild-full":
        import json
        import os

        from brain import rebuild
        from brain.redact import mask

        if not os.environ.get("BRAIN_LLM_CACHE_DIR"):
            raise SystemExit("set BRAIN_LLM_CACHE_DIR to an empty dir, or the cost is polluted")
        con = rebuild.open_copy(args.db)
        cleared = rebuild.clear_derived(con)
        s = rebuild.full_rebuild(con, args.release)
        s["cleared_rows"] = cleared
        Path(args.out).write_text(mask(json.dumps(s, indent=1)), encoding="utf-8")
        print(mask(json.dumps({"counts": s["counts"], "llm_total": s["llm_total"],
                               "wall_s_total": s["wall_s_total"]}, indent=1)))  # fmt: skip
        con.close()
    elif args.cmd == "compare":
        import json

        from brain import rebuild
        from brain.redact import mask

        inc, full = db.connect(args.db), rebuild.open_copy(args.full)
        res = rebuild.agreement(inc, full, args.release)
        res["types_incremental"] = rebuild.evidence_types(inc, args.release)
        res["types_full"] = rebuild.evidence_types(full, args.release)
        Path(args.out).write_text(mask(json.dumps(res, indent=1)), encoding="utf-8")
        print(mask(json.dumps({k: v for k, v in res.items() if k != "samples"}, indent=1)))
    elif args.cmd == "facts":
        from brain.facts import show

        show(args.release, args.subj, args.db)


if __name__ == "__main__":
    main()
