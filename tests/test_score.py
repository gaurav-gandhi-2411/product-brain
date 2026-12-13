from __future__ import annotations

import json
from pathlib import Path

import yaml

from brain import score

KINDS = {"q-1": "behaviour", "q-2": "live", "q-3": "unknown", "q-4": "live"}
SCOPES = {"q-1": "R2", "q-2": "R2", "q-3": "R1->R2", "q-4": "R1"}
QS = [
    {"id": q, "kind": KINDS[q], "release_scope": SCOPES[q], "question": f"question {q}?",
     "gold_answer": f"gold {q}", "expected_behavior": "unknown" if q == "q-3" else "answer"}
    for q in KINDS
]  # fmt: skip
SPLITS = {"q-1": "test", "q-2": "dev", "q-3": "test", "q-4": "dev"}
LEAK = {"q-2": {"scope": "R2", "reader": "A"}, "q-4": {"scope": "R1", "reader": "N"}}


def make_run(out: Path, name: str, statuses: dict[str, str], finished: bool = True) -> None:
    d = out / "eval" / name
    d.mkdir(parents=True)
    rows = [
        {"qid": q, "status": s, "repeat": 0, "rendered": f"answer for {q}",
         "calls": 3, "wall_s": 10.0, "tokens_in": 1000, "behaviour": "answer", "kind": KINDS[q]}
        if s != "error" else {"qid": q, "status": "error", "repeat": 0, "error": "limit"}
        for q, s in statuses.items()
    ]  # fmt: skip
    (d / "answers.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    per = [{"qid": q, "kind": KINDS[q], "behaviour_exact": 1.0, "behaviour_loose": 1.0,
            "ids_exist": 1.0, "release_ok": 1.0, "stale_free": 1.0}
           for q, s in statuses.items() if s != "error"]  # fmt: skip
    (d / "det_scores.json").write_text(json.dumps({"per_question": per}), encoding="utf-8")
    if finished:
        (d / "run.json").write_text(json.dumps({"code_sha": "abc1234", "repeats": 1}))


def test_load_run_missing_dir_is_not_run(tmp_path: Path) -> None:
    r = score.load_run(tmp_path, "x", "nope", "R2", ["q-1"])
    assert r.status == "not run" and not r.rows


def test_load_run_mostly_errored_is_not_run_and_unfinished_too(tmp_path: Path) -> None:
    make_run(tmp_path, "bad", {"q-1": "error", "q-2": "error", "q-3": "answer"})
    bad = score.load_run(tmp_path, "bad", "bad", "R2", ["q-1", "q-2", "q-3"])
    assert bad.status == "not run" and bad.rows == {} and len(bad.errors) == 2
    make_run(tmp_path, "run", {"q-1": "answer", "q-2": "answer"}, finished=False)
    unf = score.load_run(tmp_path, "run", "run", "R2", ["q-1", "q-2"])
    assert unf.status == "not run" and "did not finish" in unf.reason


def test_load_run_incomplete_keeps_answered_only(tmp_path: Path) -> None:
    make_run(tmp_path, "r", {"q-1": "answer", "q-2": "answer", "q-3": "error"})
    r = score.load_run(tmp_path, "r", "r", "R2", ["q-1", "q-2", "q-3"])
    assert r.status == "incomplete" and set(r.rows) == {"q-1", "q-2"} and r.errors == ["q-3"]


def test_expected_for_scopes() -> None:
    assert score.expected_for(QS, "R1") == ["q-4"]
    assert score.expected_for(QS, "R2") == ["q-1", "q-2", "q-3"]


def test_leak_classes_only_live_and_a_vs_pn() -> None:
    qmap = {q["id"]: q for q in QS}
    leak = {**LEAK, "q-1": {"scope": "R2", "reader": "A"}}
    assert score.leak_classes(leak, qmap) == {"q-2": "A", "q-4": "PN"}


def test_score_all_end_to_end_with_fake_judges(tmp_path: Path) -> None:
    make_run(tmp_path, "m6_r2_full", {"q-1": "answer", "q-2": "answer", "q-3": "answer"})
    make_run(tmp_path, "m6_r2_nograph", {"q-1": "answer", "q-2": "answer", "q-3": "answer"})
    make_run(tmp_path, "m6_r2_nolive", {"q-1": "error", "q-2": "error", "q-3": "error"})
    # no-memory and R1 dirs are missing on purpose
    cal = tmp_path / "cal.yaml"
    cal.write_text(yaml.safe_dump({"items": [
        {"question_id": "q-1", "expected_verdict": "correct", "candidate_answer": "a"},
    ]}))  # fmt: skip
    seen: list[str] = []

    def yes(p: str) -> str:
        seen.append(p)
        return '{"verdict": "correct", "reason": "ok"}'

    def split_vote(p: str) -> str:
        v = "wrong" if "q-2?" in p else "correct"
        return json.dumps({"verdict": v, "reason": "r"})

    dest = score.score_all(
        out_dir=tmp_path, judges={"haiku": yes, "qwen": split_vote}, questions=QS,
        splits=SPLITS, leak=LEAK, calibration=cal,
    )  # fmt: skip
    text = dest.read_text(encoding="utf-8")
    assert "not run" in text and "no run directory" in text
    assert "no-memory@R2" in text and "full@R1" in text
    assert "LLM consensus" in text and "disputed" in text
    assert "This ablation changed nothing: identical consensus on all 3" in text
    assert "no-live@R2" in text and "3/3 errored" not in text
    assert "0/3 answered, 3 errored" in text
    # blind: no run name or config in any prompt sent to a judge
    assert seen and not any("m6_" in p or "no-graph" in p for p in seen)
    log = [json.loads(x) for x in (tmp_path / "judge_log.jsonl").read_text().splitlines()]
    assert {x["judge"] for x in log} == {"haiku", "qwen"}
    assert not (tmp_path / "eval" / "m6_r2_nomemory").exists()  # nothing was filled in
