from __future__ import annotations

import json
import sqlite3
import subprocess
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, TypeVar

import yaml

from brain import agent as ag
from brain import db, llm, retrieve
from brain.redact import mask
from brain.score_det import score_answers, table

T = TypeVar("T")
R = TypeVar("R")

EVAL_DIR = db.ROOT / "eval"
OUT_EVAL = db.ROOT / "out" / "eval"
OUT_TRACES = db.ROOT / "out" / "traces"
MAX_WORKERS = 3


class Counter:
    """Counts how many tasks are inside the pool at once, for the concurrency test."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.now = 0
        self.peak = 0

    def enter(self) -> None:
        with self._lock:
            self.now += 1
            self.peak = max(self.peak, self.now)

    def leave(self) -> None:
        with self._lock:
            self.now -= 1


def pool_map(
    fn: Callable[[T], R], items: list[T], workers: int = MAX_WORKERS, counter: Counter | None = None
) -> list[R | Exception]:
    """Bounded pool. Order is kept, a failing task comes back as its exception."""
    workers = max(1, min(workers, MAX_WORKERS))

    def one(x: T) -> R | Exception:
        if counter:
            counter.enter()
        try:
            return fn(x)
        except Exception as e:  # noqa: BLE001 - one bad question must not stop the run
            return e
        finally:
            if counter:
                counter.leave()

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(one, items))


def load_questions() -> list[dict[str, Any]]:
    d = yaml.safe_load((EVAL_DIR / "questions.yaml").read_text(encoding="utf-8"))
    return list(d["questions"])


def load_split() -> dict[str, list[str]]:
    d = yaml.safe_load((EVAL_DIR / "split.yaml").read_text(encoding="utf-8"))
    return {k: list(v) for k, v in d.items()}


def available_releases(db_path: str | Path | None, up_to: str) -> list[str]:
    order = retrieve.release_order()
    con = db.connect(db_path)
    have = []
    for r in order[: order.index(up_to) + 1]:
        n = con.execute(
            "SELECT count(*) FROM node WHERE type = 'Source' AND "
            "json_extract(attrs, '$.release') = ?", (r,),
        ).fetchone()[0]  # fmt: skip
        if n:
            have.append(r)
    con.close()
    return have


def select_questions(
    qs: list[dict[str, Any]], split: str, have: list[str], latest: str | None = None
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """latest names the run's release: only questions that touch it are run, so an R2 run does
    not repeat the R1-scoped ones (they belong to the R1 run)."""
    ids = load_split()
    keep = set(ids["dev"] + ids["test"]) if split == "all" else set(ids[split])
    run: list[dict[str, Any]] = []
    skipped: list[tuple[str, str]] = []
    for q in qs:
        if q["id"] not in keep:
            continue
        need = ag.releases_for_scope(q["release_scope"])
        if latest and latest not in need:
            continue
        if set(need) <= set(have):
            run.append(q)
        else:
            skipped.append(
                (q["id"], f"scope {q['release_scope']} needs {sorted(set(need) - set(have))}")
            )
    return run, skipped


def _load_done(path: Path) -> dict[tuple[str, int], dict[str, Any]]:
    if not path.exists():
        return {}
    out: dict[tuple[str, int], dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("status") != "error":
            out[(r["qid"], r.get("repeat", 0))] = r
    return out


def check_learn_target(db_path: str | Path | None) -> None:
    """--learn writes into the db, so it needs a named working copy, never the real or public db."""
    from brain import cli

    if db_path is None:
        raise SystemExit("--learn needs --db with a working copy of brain.db")
    p = Path(db_path).resolve()
    if p in (cli.PUBLIC_DB.resolve(), db.DEFAULT_DB.resolve()):
        raise SystemExit(f"--learn refuses {p}: copy it and pass the copy with --db")


def learn_retry(db_path: str | Path | None, invs: list[Any], goal: str) -> dict[str, int]:
    """learn_live with a few retries: two eval processes may write the same working copy."""
    from brain import learn

    for k in range(6):
        try:
            return learn.learn_live(db_path or db.DEFAULT_DB, invs, goal)
        except sqlite3.OperationalError:
            if k == 5:
                raise
            time.sleep(2 + k)
    return {"sources": 0, "facts": 0}


def run_eval(
    release: str,
    config_name: str = "full",
    split: str = "dev",
    repeats: int = 1,
    workers: int = MAX_WORKERS,
    run_name: str = "run",
    db_path: str | Path | None = None,
    llm_factory: Callable[[ag.Config, int], ag.LLMFn] | None = None,
    out_root: Path | None = None,
    traces_root: Path | None = None,
    questions: list[dict[str, Any]] | None = None,
    learn: bool = False,
    entity_anchor: bool = False,
) -> dict[str, Any]:
    cfg = ag.config_from_name(config_name, entity_anchor)
    if learn:
        check_learn_target(db_path)
    have = available_releases(db_path, release)
    qs, skipped = select_questions(questions or load_questions(), split, have, release)
    if skipped:
        need = sorted({why for _, why in skipped})
        print(f"skipped {len(skipped)} questions, brain.db has no data for them yet: {need}")
    out_dir = (out_root or OUT_EVAL) / run_name
    trace_dir = (traces_root or OUT_TRACES) / run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    retrieve.ensure_fact_fts(db_path)  # built once here, workers only read
    all_tasks = [(q, k) for k in range(repeats) for q in qs]
    done = _load_done(out_dir / "answers.jsonl")  # a rerun after a halt skips finished questions
    tasks = [(q, k) for q, k in all_tasks if (q["id"], k) not in done]
    if done:
        print(f"resuming: {len(all_tasks) - len(tasks)} of {len(all_tasks)} already answered")
    t0 = time.time()

    dev_ids = set(load_split()["dev"])
    code_sha = subprocess.run(["git", "-C", str(Path(__file__).parent), "rev-parse", "--short",
                               "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    learn_lock = threading.Lock()  # one writer at a time into the learned db
    halt = threading.Event()  # set when the subscription window runs out; the rest would just fail

    def work(task: tuple[dict[str, Any], int]) -> dict[str, Any]:
        q, k = task
        if halt.is_set():
            raise llm.UsageLimit("run halted: usage limit hit earlier in this run")
        fn = (llm_factory or (lambda c, r: ag.default_llm(c.model, r)))(cfg, k)
        agent = ag.build_agent(cfg, db_path=db_path, llm_fn=fn, trace_dir=trace_dir)
        tag = q["id"] if k == 0 else f"{q['id']}_r{k}"
        try:
            ans = agent.run(q["question"], ag.releases_for_scope(q["release_scope"]), tag, k)
        except llm.UsageLimit:
            halt.set()
            raise
        finally:
            invs = list(agent.r.investigations)
            agent.r.close()
        row = ans.to_json()
        if learn:
            with learn_lock:
                row["learned"] = learn_retry(db_path, invs, q["question"])
        row.update({"qid": q["id"], "kind": q["kind"], "scope": q["release_scope"],
                    "split": "dev" if q["id"] in dev_ids else "test"})  # fmt: skip
        return row

    results = pool_map(work, tasks, workers)
    fresh: dict[tuple[str, int], dict[str, Any]] = {}
    for (q, k), res in zip(tasks, results, strict=True):
        if isinstance(res, Exception):
            fresh[(q["id"], k)] = {"qid": q["id"], "kind": q["kind"], "scope": q["release_scope"],
                                   "repeat": k, "status": "error",
                                   "error": mask(str(res))[:300]}  # fmt: skip
        else:
            fresh[(q["id"], k)] = res
    rows = [done.get((q["id"], k)) or fresh[(q["id"], k)] for q, k in all_tasks]
    t1 = time.time()
    answered = sum(r.get("status") != "error" for r in rows)
    print(f"answered {answered} of {len(all_tasks)}")
    with (out_dir / "answers.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    meta = {"run": run_name, "release": release, "config": cfg.name, "split": split,
            "repeats": repeats, "workers": workers, "t_start": t0, "t_end": t1,
            "n_questions": len(qs), "n_skipped": len(skipped), "wall_s": round(t1 - t0, 1),
            "halted_on_usage_limit": halt.is_set(), "code_sha": code_sha,
            "entity_anchor": entity_anchor}  # fmt: skip
    if halt.is_set():
        print("usage limit reached: rerun the same command later, finished calls come from cache")
    (out_dir / "run.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    scores = score_answers(rows, qs, db_path)
    scores["run"] = meta
    (out_dir / "det_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
    print(table(scores))
    print(f"wrote {out_dir}")
    return scores
