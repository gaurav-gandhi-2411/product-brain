from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from brain import db, pack, triage, triage2, update
from brain.agent import LLMOut
from brain.live.investigator import Investigation
from brain.retrieve import Hit

BUG: dict[str, Any] = {
    "id": "bug-xx",
    "issue_number": 77,
    "url": "https://github.com/usememos/memos/issues/77",
    "title": "Share link broken",
    "created_at": "2026-10-01",
    "closed_at": "2026-10-05",
    "reported_against": "v0.31.0",
    "pre_R1": False,
    "reference_label": "regression",
    "resolution": {"quote": "SECRETRESOLUTION by design"},
    "slice_topic": "share",
    "label_confidence": "high",
    "repro": {"r1": "works", "r2": "fails"},
    "body": "### Pre-submission Checklist\n\n- [x] boilerplate\n\n### Current Behavior\n\n"
    "share link gives 404\n\n### Regression Information\n\nworked in 0.30\n",
}
LABEL = '{"label": "regression", "reason": "r", "evidence_ids": [], "confidence": "low"}'


@pytest.fixture(autouse=True)
def _pack_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pack, "LOG_PATH", tmp_path / "pack_log.jsonl")


def fact_hit(fid: int, text: str, ev: str, vf: str = "R1", vt: str | None = None) -> Hit:
    return Hit(ev, "R2", "fact", 0.9, text, {
        "fact_id": fid, "valid_from": vf, "valid_to": vt, "status": "current",
        "evidence": [{"source_id": ev}]})  # fmt: skip


class FakeR:
    """Fixed hits per release, so each test says what the brain knows."""

    def __init__(self, r1: list[Hit] | None = None, r2: list[Hit] | None = None,
                 big_issue: bool = False) -> None:  # fmt: skip
        self.r1, self.r2, self.big = r1 or [], r2 or [], big_issue

    def graph(self, q: str, rels: list[str], limit: int = 12) -> list[Hit]:
        return list(self.r1 if rels == ["R1"] else self.r2)

    def text(self, q: str, rels: list[str], kinds: list[str] | None = None, limit: int = 8
             ) -> list[Hit]:  # fmt: skip
        if kinds == ["doc"]:
            return [
                Hit(
                    "doc:R2:usage/sharing.mdx#links",
                    "R2",
                    "doc",
                    0.7,
                    "Sharing > Links: a share link opens the memo",
                )
            ]
        if kinds == ["issue", "pr"]:
            return [Hit(f"issue:#{i}", "R1", "issue", 0.5, "x" * (4000 if self.big else 40))
                    for i in (5, 6, 7)]  # fmt: skip
        return []

    def close(self) -> None:
        pass


def obs(rel: str, n: int, path: str, status: int, method: str = "GET") -> dict[str, Any]:
    return {"id": f"live:{rel}:tri77:{n}", "release": rel, "mode": "pub", "actor": "alice",
            "tool": "http", "status": status, "screenshot_id": None, "at": "t",
            "request": {"method": method, "path": path, "json": None, "query": None},
            "body_excerpt": "body"}  # fmt: skip


def inv(rel: str, observations: list[dict[str, Any]], findings: list[str] | None = None,
        calls: int = 3) -> Investigation:  # fmt: skip
    return Investigation("g", "alice", rel, "pub", "tri77", observations, findings or [],
                         stop="done", stats={"llm_calls": calls})  # fmt: skip


def pair() -> dict[str, Investigation]:
    common = "/api/v1/memos"
    return {
        "R1": inv("R1", [obs("R1", 1, common, 200, "POST"),
                         obs("R1", 2, "/api/v1/memos/aa1111/comments", 404)],
                  ["comments are gone with the parent (404)"]),
        "R2": inv("R2", [obs("R2", 1, common, 200, "POST"),
                         obs("R2", 2, "/api/v1/memos/bb2222/comments", 200)],
                  ["comments survive the parent (200)"]),
    }  # fmt: skip


def by_obj(facts: list[triage2.LiveFact]) -> dict[tuple[str, str], triage2.LiveFact]:
    return {(f.pred, f.obj): f for f in facts}


class Calls:
    """Fake model and fake investigator that record what they were asked."""

    def __init__(self, reproducible: bool = True, tokens: int = 10) -> None:
        self.reproducible, self.tokens = reproducible, tokens
        self.prompts: list[tuple[str, str]] = []
        self.investigations: list[tuple[Any, ...]] = []

    def llm(self, prompt: str, system: str) -> LLMOut:
        self.prompts.append((prompt, system))
        if system == triage2.GATE_SYSTEM:
            body = json.dumps(
                {
                    "reproducible": self.reproducible,
                    "role": "bob",
                    "goal": "list the comments of a memo after deleting it",
                }
            )
            return LLMOut(body, tokens_in=self.tokens, tokens_out=2)
        return LLMOut(LABEL, tokens_in=self.tokens * 10, tokens_out=5)

    def investigate(self, goal: str, role: str, release: str, mode: str = "pub",
                    hints: list[str] | None = None, run_id: str | None = None,
                    max_steps: int = 8, **kw: Any) -> Investigation:  # fmt: skip
        self.investigations.append((goal, role, release, mode, run_id, max_steps))
        return pair()[release]


def run_bug(tmp_path: Path, calls: Calls, r: FakeR) -> dict[str, Any]:
    work = tmp_path / "work.db"
    db.connect(work).close()
    return triage2.triage_bug(BUG, work, calls.llm, calls.investigate, None, lambda p, memory: r)  # type: ignore[arg-type,return-value]


# ---- sufficiency ----------------------------------------------------------------------------
def test_sufficiency_counts_only_matching_behaviour_facts() -> None:
    match = fact_hit(1, "share link | grants_access_to | anonymous callers", "doc:R1:a")
    other = fact_hit(2, "private memo | visible_to | memo owner: yes", "doc:R1:b")
    reported = fact_hit(3, "share link | reported_issue | gives 404 share link", "issue:#5")
    echo = fact_hit(4, "share link | grants_access_to | echo", "issue:#77")
    s = triage2.sufficiency(BUG, FakeR(r1=[other, reported, echo], r2=[other]))  # type: ignore[arg-type]
    assert s["insufficient"] and (s["r1"], s["r2"]) == (0, 0)
    s = triage2.sufficiency(BUG, FakeR(r1=[match], r2=[other]))  # type: ignore[arg-type]
    assert not s["insufficient"] and s["r1"] == 1
    s = triage2.sufficiency(BUG, FakeR(r1=[other], r2=[match]))  # type: ignore[arg-type]
    assert not s["insufficient"] and s["r2"] == 1


def test_short_report_needs_all_of_its_few_words() -> None:
    bug = {**BUG, "title": "Unable to open PDFs", "body": ""}
    assert triage2.report_stems(bug) == {"pdf"}
    hit = fact_hit(5, "pdf | served_as | attachment download", "doc:R1:x")
    assert triage2.matching_facts(bug, [hit]) == [hit]
    other = fact_hit(6, "memo | visible_to | guest: no", "doc:R1:y")
    assert triage2.matching_facts(bug, [other]) == []


def test_parse_gate_needs_a_true_boolean_and_a_goal() -> None:
    g = triage2.parse_gate('{"reproducible": true, "goal": "open /x", "role": "Bob"}')
    assert g == {"reproducible": True, "goal": "open /x", "role": "bob"}
    assert not triage2.parse_gate('{"reproducible": "true", "goal": "x"}')["reproducible"]
    assert not triage2.parse_gate('{"reproducible": true, "goal": ""}')["reproducible"]
    assert triage2.parse_gate("nope")["role"] == triage2.DEFAULT_ROLE


# ---- gating ---------------------------------------------------------------------------------
def test_sufficient_brain_skips_gate_and_live(tmp_path: Path) -> None:
    c = Calls()
    match = fact_hit(1, "share link | grants_access_to | anonymous callers", "doc:R1:a")
    row = run_bug(tmp_path, c, FakeR(r1=[match]))
    assert c.investigations == [] and len(c.prompts) == 1
    assert row["counters"]["llm_calls"] == 1 and row["live"]["gated"] is False


def test_not_reproducible_stops_after_the_gate(tmp_path: Path) -> None:
    c = Calls(reproducible=False)
    row = run_bug(tmp_path, c, FakeR())
    assert c.investigations == [] and len(c.prompts) == 2
    assert row["live"]["gated"] and row["live"]["reproducible"] is False
    assert row["counters"]["live_investigations"] == 0 and row["predicted"] == "regression"


def test_reproducible_runs_one_pair_r1_then_r2(tmp_path: Path) -> None:
    c = Calls()
    row = run_bug(tmp_path, c, FakeR())
    assert [(i[2], i[3], i[5]) for i in c.investigations] == [("R1", "pub", 8), ("R2", "pub", 8)]
    assert {i[4] for i in c.investigations} == {"tri77"} and c.investigations[0][1] == "bob"
    ct = row["counters"]
    assert ct["live_investigations"] == 2 and ct["live_pairs"] == 1
    assert ct["llm_calls"] == 2 + 3 + 3  # gate, label, and the steps of both investigations
    assert ct["tokens_in"] == 10 + 100 and ct["tokens_out"] == 2 + 5 and ct["wall_s"] >= 0
    assert row["live"]["investigated"] and row["live"]["facts"] > 0
    con = sqlite3.connect(tmp_path / "work.db")
    assert con.execute("SELECT count(*) FROM fact WHERE created_by = 'live'").fetchone()[0] > 0
    assert con.execute("SELECT count(*) FROM node WHERE id LIKE 'live:R1:tri77:%'").fetchone()[0]


def test_the_committed_db_is_refused() -> None:
    with pytest.raises(ValueError):
        triage2.triage_bug(BUG, db.DEFAULT_DB, Calls().llm, Calls().investigate)
    with pytest.raises(ValueError):
        triage2.copy_db(db.DEFAULT_DB, db.DEFAULT_DB)


# ---- fact validity --------------------------------------------------------------------------
def test_validity_by_release_seen() -> None:
    f = by_obj(triage2.derive_live(pair(), "g"))
    post = next(x for x in triage2.derive_live(pair(), "g") if x.subj.startswith("POST"))
    assert (post.valid_from, post.valid_to) == ("R1", None)
    assert {e[0].split(":")[1] for e in post.evidence} == {"R1", "R2"}
    gets = {x.obj: x for x in triage2.derive_live(pair(), "g")
            if x.subj == "GET /api/v1/memos/{id}/comments as alice"}  # fmt: skip
    assert (gets["status 404"].valid_from, gets["status 404"].valid_to) == ("R1", "R1")
    assert (gets["status 200"].valid_from, gets["status 200"].valid_to) == ("R2", None)
    assert {e[0].split(":")[1] for e in gets["status 404"].evidence} == {"R1"}
    r1f = f[(triage2.PRED_FINDING, "comments are gone with the parent (404)")]
    assert (r1f.valid_from, r1f.valid_to) == ("R1", "R1") and r1f.evidence


def test_identical_findings_become_one_fact_seen_at_both() -> None:
    p = pair()
    p["R1"].findings, p["R2"].findings = ["Reply 404 for id 12"], ["reply 404 for id 99"]
    fs = [x for x in triage2.derive_live(p, "g") if x.pred == triage2.PRED_FINDING]
    assert len(fs) == 1 and (fs[0].valid_from, fs[0].valid_to) == ("R1", None)


def test_a_run_without_observations_writes_nothing() -> None:
    p = pair()
    p["R2"] = inv("R2", [])
    assert triage2.derive_live(p, "g") == []


def test_written_facts_pass_the_staleness_checks(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "w.db")
    ids = triage2.write_live_facts(con, "tri77", pair(), "g")
    assert ids and update.check_staleness(con) == {
        "current_without_support": [],
        "as_of_mismatch": [],
        "retired_malformed": [],
    }
    st = dict(con.execute("SELECT id, status FROM fact").fetchall())
    assert set(st.values()) == {"current", "retired"}
    n = con.execute("SELECT count(*) FROM fact").fetchone()[0]
    triage2.write_live_facts(con, "tri77", pair(), "g")  # a rerun replaces, never stacks
    assert con.execute("SELECT count(*) FROM fact").fetchone()[0] == n


def test_live_items_are_per_report_and_tagged(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "w.db")
    triage2.write_live_facts(con, "tri77", pair(), "g")
    other = pair()
    for i in other.values():
        for o in i.observations:
            o["id"] = o["id"].replace("tri77", "tri99")
    triage2.write_live_facts(con, "tri99", other, "g")
    mine = triage2.live_items(con, "tri77")
    assert mine and all(it.text.startswith("LIVE FACT valid") for it in mine)
    assert all("tri99" not in i for it in mine for i in it.source_ids)
    assert len(mine) == len(triage2.live_items(con, "tri99"))


# ---- context and prompt ---------------------------------------------------------------------
def test_doc_share_is_reserved_against_a_wall_of_issues() -> None:
    docf = fact_hit(9, "share link | grants_access_to | the memo", "doc:R2:usage/sharing.mdx#a",
                    vf="R2")  # fmt: skip
    p = triage2.build_context2(BUG, FakeR(r2=[docf], big_issue=True))  # type: ignore[arg-type]
    assert p.tokens <= pack.BUDGET_TRIAGE_PER_REPORT
    assert "doc:R2:usage/sharing.mdx#a" in p.text and "DOC (R2)" in p.text
    assert "doc:R2:usage/sharing.mdx#links" in p.text
    assert p.text.count("issue:#") >= 1  # candidates still get the rest of the budget


def test_context_carries_live_facts_and_stays_in_budget(tmp_path: Path) -> None:
    con = db.connect(tmp_path / "w.db")
    triage2.write_live_facts(con, "tri77", pair(), "g")
    items = triage2.live_items(con, "tri77")
    p = triage2.build_context2(BUG, FakeR(big_issue=True), items)  # type: ignore[arg-type]
    assert "LIVE FACT valid R1..R1" in p.text and "LIVE FACT valid R2..now" in p.text
    assert p.tokens <= pack.BUDGET_TRIAGE_PER_REPORT
    assert "issue:#77" not in p.text


def test_no_label_or_resolution_reaches_any_prompt(tmp_path: Path) -> None:
    c = Calls()
    run_bug(tmp_path, c, FakeR())
    assert len(c.prompts) == 2
    for prompt, _ in c.prompts:
        assert "SECRETRESOLUTION" not in prompt and "reference_label" not in prompt
        assert "boilerplate" not in prompt and "worked in 0.30" in prompt
    assert "SECRETRESOLUTION" not in " ".join(str(i) for i in c.investigations)
    assert "tool result" not in c.prompts[-1][0]  # the transcript never goes to the labeller


# ---- run ------------------------------------------------------------------------------------
def test_copy_db_and_run_leave_the_source_alone(tmp_path: Path) -> None:
    src, work = tmp_path / "src.db", tmp_path / "t.db"
    db.connect(src).close()
    bugs = tmp_path / "bugs.json"
    bugs.write_text(json.dumps([BUG]), encoding="utf-8")
    c = Calls()
    (tmp_path / "out").mkdir()
    v1row = {"id": "bug-xx", "predicted": "bug_not_regression", "reference": "regression"}
    v1m = triage.metrics([v1row])
    v1run = {"calls": 1, "cached": 0, "tokens_in": 5, "tokens_out": 6, "wall_s": 1.0}
    (tmp_path / "out" / "triage_report.json").write_text(
        json.dumps({"metrics": v1m, "run": v1run, "rows": [v1row]}), encoding="utf-8"
    )
    (tmp_path / "out" / "triage_report.md").write_text("V1TABLE\n", encoding="utf-8")
    res = triage2.run_triage2(
        bugs,
        src,
        work,
        c.llm,
        out_dir=tmp_path / "out",
        investigate_fn=c.investigate,
        retriever_factory=lambda p, memory: FakeR(),
    )  # type: ignore[arg-type,return-value]
    assert sqlite3.connect(src).execute("SELECT count(*) FROM fact").fetchone()[0] == 0
    assert (
        sqlite3.connect(work)
        .execute("SELECT count(*) FROM fact WHERE created_by = 'live'")
        .fetchone()[0]
        > 0
    )
    assert res["run"]["live_pairs"] == 1 and res["metrics"]["n"] == 1
    md = (tmp_path / "out" / "triage2_report.md").read_text(encoding="utf-8")
    assert "Triage report v2" in md and "| pair |" in md
    assert json.loads((tmp_path / "out" / "triage2_report.json").read_text())["metrics"]["n"] == 1
    both = (tmp_path / "out" / "triage_report.md").read_text(encoding="utf-8")
    assert "v1 and v2" in both and both.endswith("V1TABLE\n") and "no held-out set" in both
    assert (tmp_path / "out" / "triage_report_v1.md").read_text(encoding="utf-8") == "V1TABLE\n"
