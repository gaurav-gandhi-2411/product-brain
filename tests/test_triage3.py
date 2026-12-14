from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from brain import db, triage3
from brain.agent import LLMOut
from brain.live.investigator import Investigation
from brain.triage2 import GATE_SYSTEM
from brain.triage3 import Claim, Fact

BUG: dict[str, Any] = {
    "id": "bug-xx", "issue_number": 77, "url": "https://github.com/usememos/memos/issues/77",
    "title": "Comments survive deleting a memo", "created_at": "2026-10-01",
    "reported_against": "v0.31.0", "reference_label": "regression",
    "resolution": {"quote": "SECRETRESOLUTION"},
    "body": "### Current Behavior\n\ncomments stay after the parent memo is deleted\n",
}
CLAIM = {
    "subject": "comments of a deleted memo", "predicate": "removed with the parent",
    "expected": "comments are deleted with the parent", "actual": "comments stay orphaned",
    "keywords": ["memo", "comment"],
    "endpoint": {"method": "get", "path": "/api/v1/memos/{id}", "actor": "alice",
                 "expected_status": 404},
}  # fmt: skip


def claim(**kw: Any) -> Claim:
    c = triage3.parse_claim(json.dumps({**CLAIM, **kw}))
    assert c is not None
    return c


def fact(i: int, subj: str, pred: str, obj: str, vf: str = "R1", vt: str | None = None,
         ev: list[str] | None = None) -> Fact:  # fmt: skip
    return Fact(i, subj, pred, obj, vf, vt, "ingest", ev or [])


# ---- claim ----------------------------------------------------------------------------------
def test_parse_claim_reads_endpoint_and_rejects_bad_shapes() -> None:
    c = claim()
    assert c.endpoint == {"method": "GET", "path": "/api/v1/memos/{id}", "expected_status": 404,
                          "actor": "alice"}  # fmt: skip
    assert claim(endpoint={"method": "FETCH", "path": "/x", "expected_status": 200}).endpoint is None
    assert claim(endpoint={"method": "GET", "path": "/x", "expected_status": "404"}).endpoint is None
    assert triage3.parse_claim("not json") is None
    assert triage3.parse_claim(json.dumps({"subject": "", "expected": "a"})) is None


def test_claim_prompt_carries_no_label_or_resolution() -> None:
    p = triage3.claim_prompt(BUG)
    assert "SECRETRESOLUTION" not in p and "regression" not in p.split("Bug report:")[1].lower()


def test_stems_drop_generic_and_plurals() -> None:
    assert triage3.stems("Comments are working when memos 12") == {"comment"}
    assert triage3.stems("delete deleted deleting deletes") == {"delet"}


# ---- rules ----------------------------------------------------------------------------------
def test_static_regression_needs_a_fact_retired_at_r1_that_states_the_expectation() -> None:
    c = claim()
    good = fact(1, "comment of deleted memo", "removed_with_parent", "comments deleted with parent",
                vt="R1")  # fmt: skip
    still_open = fact(2, "comment of deleted memo", "removed_with_parent", "comments deleted with parent")
    says_reported = fact(3, "comment of deleted memo", "removed_with_parent", "comments stay orphaned",
                         vt="R1")  # fmt: skip
    off_topic = fact(4, "rss feed", "exposes_via", "comments deleted with parent", vt="R1")
    successor = fact(5, "comment of deleted memo", "removed_with_parent", "comments stay orphaned",
                     "R2")  # fmt: skip
    r = triage3.rule_static_regression(c, [good, still_open, says_reported, off_topic, successor])
    assert r and r["fact_ids"] == [1, 5]
    # the R1 fact alone, with no R2 fact saying what the reporter sees, is not enough
    assert triage3.rule_static_regression(c, [good, still_open, says_reported, off_topic]) is None
    assert triage3.rule_static_regression(c, [still_open, says_reported, successor]) is None


def _resp(i: int, status: int, vf: str, vt: str | None, path: str = "/api/v1/memos/{id}",
          method: str = "GET") -> Fact:  # fmt: skip
    return fact(i, f"{method} {path} as alice", "observed_response", f"status {status}", vf, vt)


def test_live_regression_ok_at_r1_not_at_r2() -> None:
    c = claim()
    live = [_resp(1, 404, "R1", "R1"), _resp(2, 200, "R1", None)]
    r = triage3.rule_live_regression(c, live)
    assert r and 1 in r["fact_ids"]
    # 404 at both releases: not a regression
    assert triage3.rule_live_regression(c, [_resp(3, 404, "R1", None)]) is None
    # R2 never observed on that endpoint: no claim about R2 is made
    assert triage3.rule_live_regression(c, [_resp(4, 404, "R1", "R1")]) is None
    # an unrelated endpoint does not count
    other = _resp(5, 404, "R1", "R1", path="/api/v1/shares/{id}")
    assert triage3.rule_live_regression(c, [other, _resp(6, 200, "R2", None)]) is None


def test_findings_never_decide_a_regression() -> None:
    r1 = fact(1, "live check: g", "observed_finding", "comments deleted with the parent", "R1", "R1")
    r2 = fact(2, "live check: g", "observed_finding", "comments stay orphaned", "R2", None)
    assert triage3.rule_live_regression(claim(endpoint=None), [r1, r2]) is None
    assert triage3.rule_live_regression(claim(), [r1, r2]) is None


def test_goal_gets_the_endpoint_check_without_the_expected_status() -> None:
    g = triage3.goal_with_check("Delete a memo.", claim().endpoint or {})
    assert "GET /api/v1/memos/{id} as alice" in g and "404" not in g


def test_expected_needs_doc_or_stated_intent_valid_at_r2() -> None:
    c = claim()
    doc = fact(1, "comment of deleted memo", "removed_with_parent", "comments stay orphaned", "R2",
               ev=["doc:R2:x.mdx#a"])  # fmt: skip
    code_only = fact(2, "comment of deleted memo", "removed_with_parent", "comments stay orphaned",
                     "R2", ev=["code:R2:x.go"])  # fmt: skip
    intent_issue = fact(3, "comment of deleted memo removed with parent", "intended_behavior", "comments stay orphaned", "R2",
                        ev=["issue:#9"])  # fmt: skip
    retired = fact(4, "comment of deleted memo", "removed_with_parent", "comments stay orphaned", "R1",
                   "R1", ev=["doc:R1:x.mdx#a"])  # fmt: skip
    r = triage3.rule_expected(c, [doc, code_only, intent_issue, retired])
    assert r and r["fact_ids"] == [1, 3]


def test_duplicate_needs_a_closer_topic_match() -> None:
    c = claim(subject="comment of deleted memo orphaned", keywords=["memo", "comment", "delete"])
    dup = fact(1, "comment of deleted memo removed with parent", "reported_issue", "comments stay orphaned",
               ev=["issue:#5"])  # fmt: skip
    weak = fact(2, "memo", "reported_issue", "comments stay orphaned", ev=["issue:#6"])
    fix_pr = fact(3, "comment of deleted memo removed with parent", "reported_issue",
                  "comments stay orphaned", ev=["pr:#7"])  # fmt: skip
    r = triage3.rule_duplicate(c, [dup, weak, fix_pr])
    assert r and r["fact_ids"] == [1]


def test_decide_order_and_default() -> None:
    c = claim(endpoint=None)
    reg = fact(1, "comment of deleted memo", "removed_with_parent", "comments deleted with parent", vt="R1")
    doc = fact(2, "comment of deleted memo", "removed_with_parent", "comments stay orphaned", "R2", ev=["doc:R2:a#b"])
    sreg = triage3.rule_static_regression(c, [reg, doc])
    d = triage3.decide(c, [reg, doc], [], sreg)
    assert (d["label"], d["rule"]) == ("regression", "regression_static")
    d = triage3.decide(c, [doc], [], None)
    assert (d["label"], d["rule"]) == ("expected", "expected")
    d = triage3.decide(c, [], [], None)
    assert (d["label"], d["rule"], d["fact_ids"]) == ("bug_not_regression", "default", [])


def test_own_issue_facts_are_excluded(tmp_path: Path) -> None:
    p = tmp_path / "b.db"
    con = db.connect(p)
    for fid, ev in ((1, "issue:#77"), (2, "issue:#78")):
        con.execute("INSERT INTO fact(id, subj, pred, obj, confidence, valid_from, status, "
                    "created_by) VALUES (?,?,?,?,?,?,?,?)",
                    (fid, "memo", "reported_issue", "x", 0.9, "R1", "current", "ingest"))  # fmt: skip
        con.execute("INSERT INTO fact_evidence(fact_id, source_id, span) VALUES (?,?,?)",
                    (fid, ev, ""))  # fmt: skip
    con.commit()
    assert [f.id for f in triage3.load_facts(con, 77)] == [2]
    con.close()


# ---- one bug, with a fake model and a fake investigator -------------------------------------
class Fakes:
    def __init__(self, reproducible: bool = True) -> None:
        self.reproducible = reproducible
        self.prompts: list[str] = []
        self.runs: list[str] = []

    def llm(self, prompt: str, system: str) -> LLMOut:
        self.prompts.append(prompt)
        if system == GATE_SYSTEM:
            return LLMOut(json.dumps({"reproducible": self.reproducible, "role": "alice",
                                      "goal": "delete a memo then fetch its comment"}))  # fmt: skip
        return LLMOut(json.dumps(CLAIM), tokens_in=5, tokens_out=2)

    def investigate(self, goal: str, role: str, release: str, mode: str = "pub",
                    hints: list[str] | None = None, run_id: str | None = None,
                    max_steps: int = 8, **kw: Any) -> Investigation:  # fmt: skip
        self.runs.append(release)
        status = 404 if release == "R1" else 200
        o = {"id": f"live:{release}:tri77:1", "release": release, "mode": "pub", "actor": "alice",
             "tool": "http", "status": status, "screenshot_id": None, "at": "t",
             "request": {"method": "GET", "path": "/api/v1/memos/ab12cd", "json": None,
                         "query": None}, "body_excerpt": "b"}  # fmt: skip
        return Investigation("g", role, release, mode, run_id or "", [o], [], stop="done",
                             stats={"llm_calls": 2})  # fmt: skip


class FakeR:
    def text(self, *a: Any, **k: Any) -> list[Any]:
        return []

    def close(self) -> None:
        pass


def _work(tmp_path: Path) -> Path:
    p = tmp_path / "work.db"
    db.connect(p).close()
    return p


def test_bug_goes_live_and_reads_the_decision_from_live_facts(tmp_path: Path) -> None:
    f = Fakes()
    row = triage3.triage_bug3(BUG, _work(tmp_path), f.llm, f.investigate, None,
                              lambda p, m: FakeR())  # type: ignore[arg-type,return-value]
    assert f.runs == ["R1", "R2"]
    assert row["predicted"] == "regression" and row["rule"] == "regression_live"
    assert row["fact_ids"] and row["live"]["investigated"]
    assert row["counters"]["live_investigations"] == 2


def test_not_reproducible_means_no_live_run_and_default_label(tmp_path: Path) -> None:
    f = Fakes(reproducible=False)
    row = triage3.triage_bug3(BUG, _work(tmp_path), f.llm, f.investigate, None,
                              lambda p, m: FakeR())  # type: ignore[arg-type,return-value]
    assert f.runs == [] and row["predicted"] == "bug_not_regression" and row["rule"] == "default"


def test_unusable_claim_is_unparsed_not_a_guess(tmp_path: Path) -> None:
    row = triage3.triage_bug3(BUG, _work(tmp_path), lambda p, s: LLMOut("nope"),
                              Fakes().investigate)  # fmt: skip
    assert row["predicted"] == "unparsed"


def test_the_committed_db_is_refused() -> None:
    f = Fakes()
    with pytest.raises(ValueError):
        triage3.triage_bug3(BUG, db.DEFAULT_DB, f.llm, f.investigate)


# ---- frozen sets ----------------------------------------------------------------------------
def _eval_dir(tmp_path: Path, tamper: str | None = None) -> Path:
    import hashlib

    d = tmp_path / "eval"
    d.mkdir(parents=True)
    for data, frozen in (("bugs.json", "FROZEN_BUGS"), ("bugs_holdout.json", "FROZEN_BUGS_HOLDOUT")):
        body = json.dumps([BUG]).encode()
        (d / frozen).write_text(hashlib.sha256(body).hexdigest() + "  x\n", encoding="utf-8")
        (d / data).write_bytes(body + (b" " if tamper == data else b""))
    return d


def test_frozen_hashes_must_match_for_both_sets(tmp_path: Path) -> None:
    triage3.check_frozen(_eval_dir(tmp_path))
    for name in ("bugs.json", "bugs_holdout.json"):
        d = _eval_dir(tmp_path / name.split(".")[0], tamper=name)
        with pytest.raises(SystemExit, match="does not match"):
            triage3.check_frozen(d)


def test_holdout_runs_once(tmp_path: Path) -> None:
    f = Fakes(reproducible=False)
    ed, out = _eval_dir(tmp_path), tmp_path / "out"
    src = _work(tmp_path)
    kw: dict[str, Any] = {"src_db": src, "work_db": tmp_path / "w.db", "llm_fn": f.llm,
                          "investigate_fn": f.investigate, "out_dir": out, "eval_dir": ed,
                          "retriever_factory": lambda p, m: FakeR()}  # fmt: skip
    res = triage3.run_set("holdout", **kw)
    assert res["metrics"]["n"] == 1 and (out / triage3.HOLDOUT_OUT).exists()
    with pytest.raises(SystemExit, match="run once"):
        triage3.run_set("holdout", **kw)


def test_report_renders_dev_and_holdout(tmp_path: Path) -> None:
    f = Fakes(reproducible=False)
    ed, out = _eval_dir(tmp_path), tmp_path / "out"
    src = _work(tmp_path)
    kw: dict[str, Any] = {"src_db": src, "work_db": tmp_path / "w.db", "llm_fn": f.llm,
                          "investigate_fn": f.investigate, "out_dir": out, "eval_dir": ed,
                          "retriever_factory": lambda p, m: FakeR()}  # fmt: skip
    triage3.run_set("dev", **kw)
    triage3.run_set("holdout", **kw)
    (out / "triage_report.md").write_text("# v1\n", encoding="utf-8")
    md = triage3.write_report(out).read_text(encoding="utf-8")
    assert "Headline: v3 on the held-out 8" in md and "Confusion matrix" in md
    assert (out / "triage_report.md").read_text(encoding="utf-8").startswith("See out/triage3")
    assert json.loads((out / "triage3_report.json").read_text(encoding="utf-8"))["holdout"]
