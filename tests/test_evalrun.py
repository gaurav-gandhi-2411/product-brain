from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fixture_db import CODE_A, LIVE_PROT, SHARING, build

from brain import evalrun, runstats, score_det
from brain.evalrun import Counter, pool_map


def test_pool_never_exceeds_three_and_reaches_three() -> None:
    c = Counter()

    def slow(x: int) -> int:
        time.sleep(0.05)
        return x * 2

    out = pool_map(slow, list(range(12)), workers=10, counter=c)  # asks for 10, gets 3
    assert out == [x * 2 for x in range(12)]
    assert c.peak == 3 and c.now == 0


def test_pool_returns_exceptions_in_order() -> None:
    def f(x: int) -> int:
        if x == 1:
            raise ValueError("boom")
        return x

    out = pool_map(f, [0, 1, 2], workers=2)
    assert out[0] == 0 and isinstance(out[1], ValueError) and out[2] == 2


def test_select_questions_skips_scopes_without_data() -> None:
    qs = evalrun.load_questions()
    run, skipped = evalrun.select_questions(qs, "dev", ["R1"])
    assert run and {q["release_scope"] for q in run} == {"R1"}
    assert len(run) + len(skipped) == len(evalrun.load_split()["dev"])
    both, _ = evalrun.select_questions(qs, "dev", ["R1", "R2"])
    assert {q["release_scope"] for q in both} == {"R1", "R2", "R1->R2"}
    r2, _ = evalrun.select_questions(qs, "dev", ["R1", "R2"], latest="R2")
    assert {q["release_scope"] for q in r2} == {"R2", "R1->R2"}


GOLD = [
    {"type": "doc", "release": "R1", "path": "content/docs/usage/sharing.mdx",
     "heading": "Visibility levels"},
    {"type": "code", "release": "R1", "path": "server/a.go", "symbol": "CheckA"},
    {"type": "app", "release": "R1", "mode": "pub", "actor": "bob", "request": "GET /x",
     "status": 200, "observed": "visibility PROTECTED"},
]  # fmt: skip


def _q(**kw: Any) -> dict[str, Any]:
    base = {"id": "q-001", "kind": "behaviour", "release_scope": "R1",
            "expected_behavior": "answer", "gold_evidence": GOLD}  # fmt: skip
    return {**base, **kw}


def test_score_one_flags_stale_and_wrong_behaviour(tmp_path: Path) -> None:
    from brain import db

    p = build(tmp_path / "s.db")
    con = db.connect(p)
    row = {"behaviour": "unknown", "evidence_ids": [SHARING, "doc:R2:usage/spaces.mdx#spaces"],
           "retrieved_ids": [SHARING, CODE_A],
           "served_facts": [{"fact_id": 9, "release": "R1", "valid_from": "R2", "valid_to": None},
                            {"fact_id": 8, "release": "R1", "valid_from": "R1", "valid_to": "R1"},
                            {"fact_id": 7, "release": "R1", "valid_from": "R1", "valid_to": None}],
           "calls": 3, "wall_s": 1.0}  # fmt: skip
    s = score_det.score_one(row, _q(), con)
    assert s["stale_free"] == 0.0 and s["stale_facts"] == [9]  # 8 ended at R1, still fine there
    assert s["behaviour_exact"] == 0.0 and s["release_ok"] == 0.0 and s["ids_exist"] == 1.0
    # two of three locators resolve to ids; the app one is counted apart, not as a miss
    assert s["recall_cited"] == 0.5 and s["recall_retrieved"] == 1.0
    assert s["resolvable"] == 2 / 3 and s["app_locators"] == 1
    assert s["abstain_ok"] is None and s["absent_probe"] is None
    row2 = {
        **row,
        "behaviour": "answer_with_conflict",
        "evidence_ids": [SHARING],
        "served_facts": [],
    }
    s2 = score_det.score_one(row2, _q(), con)
    assert s2["behaviour_exact"] == 0.0 and s2["behaviour_loose"] == 1.0
    assert s2["ids_exist"] == 1.0 and s2["release_ok"] == 1.0 and s2["stale_free"] == 1.0


def test_score_one_abstain_and_provable_absent(tmp_path: Path) -> None:
    from brain import db

    p = build(tmp_path / "a.db")
    con = db.connect(p)
    pid = con.execute("SELECT id FROM probe").fetchone()[0]
    q = _q(expected_behavior="unknown", gold_evidence=[], provable_absent=True)
    hit = score_det.score_one({"behaviour": "unknown", "evidence_ids": [f"probe:{pid}"]}, q, con)
    assert hit["abstain_ok"] == 1.0 and hit["absent_probe"] == 1.0
    assert hit["recall_cited"] is None and hit["resolvable"] is None
    miss = score_det.score_one({"behaviour": "answer", "evidence_ids": [SHARING]}, q, con)
    assert miss["abstain_ok"] == 0.0 and miss["absent_probe"] == 0.0
    # a query-time observation is not in the db; it must not read as a made-up id
    live = score_det.score_one({"behaviour": "answer", "evidence_ids": ["live:R1:r1:1"]}, _q(), con)
    assert live["ids_exist"] == 1.0


class ScriptLLM:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def __call__(self, prompt: str, system: str) -> str:
        if self.fail:
            raise RuntimeError("rate limited for good")
        if "EVIDENCE." in prompt:
            return json.dumps({"status": "answer", "answer_line": "Signed-in users can read it.",
                               "claims": [{"text": "In R1 a signed-in user can read it.",
                                           "evidence_ids": [LIVE_PROT]}]})  # fmt: skip
        if "ROUND 1" in prompt:
            return json.dumps({"routes": [{"route": "graph", "query": "protected memo guest"},
                                          {"route": "text", "query": "protected memo signed-in"}]})  # fmt: skip
        return json.dumps({"have_enough": True})


def test_run_eval_end_to_end_on_fixture(tmp_path: Path) -> None:
    p = build(tmp_path / "e.db")
    scores = evalrun.run_eval(
        "R1", "full", "dev", repeats=2, workers=3, run_name="t", db_path=p,
        llm_factory=lambda c, k: ScriptLLM(), out_root=tmp_path / "out", traces_root=tmp_path / "tr",
    )  # fmt: skip
    rows = [
        json.loads(x) for x in (tmp_path / "out" / "t" / "answers.jsonl").read_text().splitlines()
    ]
    n = scores["overall"]["n"]
    assert n == len(rows) == 2 * scores["run"]["n_questions"] and scores["overall"]["errors"] == 0
    assert (tmp_path / "out" / "t" / "det_scores.json").exists()
    assert {r["repeat"] for r in rows} == {0, 1}
    assert len(list((tmp_path / "tr" / "t").glob("*.jsonl"))) == n
    assert all(r["status"] == "answer" for r in rows)
    assert "ALL" in score_det.table(scores)


def test_run_eval_records_a_failed_question_and_goes_on(tmp_path: Path) -> None:
    p = build(tmp_path / "f.db")
    scores = evalrun.run_eval(
        "R1", "full", "dev", run_name="bad", db_path=p, llm_factory=lambda c, k: ScriptLLM(True),
        out_root=tmp_path / "out", traces_root=tmp_path / "tr",
    )  # fmt: skip
    assert scores["overall"]["errors"] == scores["overall"]["n"] > 0
    assert scores["overall"]["behaviour_exact"] == 0.0


def test_usage_limit_halts_the_run_without_retrying_every_question(tmp_path: Path) -> None:
    from brain import llm

    seen: list[str] = []

    def factory(c: Any, k: int) -> Any:
        def fn(prompt: str, system: str) -> str:
            seen.append(prompt)
            raise llm.UsageLimit("You've hit your 5-hour limit")

        return fn

    p = build(tmp_path / "h.db")
    scores = evalrun.run_eval(
        "R1", "full", "dev", workers=1, run_name="halt", db_path=p, llm_factory=factory,
        out_root=tmp_path / "out", traces_root=tmp_path / "tr",
    )  # fmt: skip
    meta = json.loads((tmp_path / "out" / "halt" / "run.json").read_text())
    assert meta["halted_on_usage_limit"] is True
    assert len(seen) == 1 and scores["overall"]["errors"] == scores["overall"]["n"]


def test_rerun_skips_questions_already_answered(tmp_path: Path) -> None:
    p = build(tmp_path / "r.db")
    kw = {"db_path": p, "out_root": tmp_path / "out", "traces_root": tmp_path / "tr",
          "run_name": "res", "workers": 1}  # fmt: skip
    first = evalrun.run_eval("R1", "full", "dev", llm_factory=lambda c, k: ScriptLLM(), **kw)
    n = first["overall"]["n"]
    calls: list[int] = []

    def counting(c: Any, k: int) -> Any:
        def fn(prompt: str, system: str) -> str:
            calls.append(1)
            return ScriptLLM()(prompt, system)

        return fn

    again = evalrun.run_eval("R1", "full", "dev", llm_factory=counting, **kw)
    assert calls == [] and again["overall"]["n"] == n and again["overall"]["errors"] == 0


def test_runstats_reads_window_and_cache_rate(tmp_path: Path) -> None:
    run = tmp_path / "r"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({"run": "r", "t_start": 100, "t_end": 200,
                                              "wall_s": 100, "workers": 3}))  # fmt: skip
    rows = [{"kind": "behaviour", "status": "answer", "calls": 4, "tokens_in": 10,
             "tokens_out": 2, "wall_s": 30.0}]  # fmt: skip
    (run / "answers.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    log = tmp_path / "log.jsonl"
    log.write_text("\n".join(json.dumps(c) for c in [
        {"ts": 120, "model": "sonnet", "cached": False, "wall_s": 10.0},
        {"ts": 130, "model": "sonnet", "cached": False, "wall_s": 20.0},
        {"ts": 140, "model": "sonnet", "cached": True, "wall_s": 0.0},
        {"ts": 50, "model": "sonnet", "cached": False, "wall_s": 99.0},
        {"ts": 150, "model": "haiku", "cached": False, "wall_s": 99.0},
    ]))  # fmt: skip
    s = runstats.summarise(run, log)
    assert s["calls_not_cached"] == 2 and s["cache_hit_rate"] == round(1 / 3, 3)
    assert s["calls_per_question_mean"] == 4.0 and s["call_wall_p50_s"] in (10.0, 20.0)


def test_learn_target_refuses_real_and_public_db(tmp_path: Path) -> None:
    import pytest

    from brain import cli, db

    for bad in (None, cli.PUBLIC_DB, db.DEFAULT_DB):
        with pytest.raises(SystemExit):
            evalrun.check_learn_target(bad)
    evalrun.check_learn_target(tmp_path / "copy.db")
