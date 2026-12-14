from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fixture_db import CODE_A, CODE_B, DOC_R2, LIVE_PROT, LIVE_R2, SHARING, build

from brain import agent as ag
from brain import db
from brain.retrieve import Retriever


class Fake:
    """Scripted model: planner replies by round, answer reply by a callable or dict."""

    def __init__(self, plans: list[dict[str, Any]], answer: dict[str, Any] | str) -> None:
        self.plans = list(plans)
        self.answer = answer
        self.prompts: list[str] = []

    def __call__(self, prompt: str, system: str) -> str:
        self.prompts.append(prompt)
        if "EVIDENCE." in prompt:
            return self.answer if isinstance(self.answer, str) else json.dumps(self.answer)
        return json.dumps(self.plans.pop(0))


ROUND1 = {
    "routes": [
        {"route": "graph", "query": "protected memo guest"},
        {"route": "text", "query": "protected memo signed-in"},
    ]
}
ENOUGH = {"routes": [], "have_enough": True, "missing": [], "next_routes": []}


def good_answer(**kw: Any) -> dict[str, Any]:
    base = {
        "status": "answer",
        "answer_line": "Signed-in users can read a protected memo in R1.",
        "claims": [
            {
                "text": "In R1 any signed-in user can read a PROTECTED memo.",
                "evidence_ids": [LIVE_PROT, SHARING],
            },
        ],
        "conflict_note": "",
        "missing": [],
        "ab_question": "",
        "confidence_hint": "high",
    }
    return {**base, **kw}


@pytest.fixture()
def dbp(tmp_path: Path) -> Path:
    return build(tmp_path / "a.db")


def run(
    dbp: Path,
    fake: Fake,
    releases: list[str] | None = None,
    cfg: ag.Config | None = None,
    trace: Path | None = None,
    q: str = "Can a member read a protected memo?",
) -> ag.Answer:
    agent = ag.Agent(Retriever(dbp), fake, cfg or ag.Config(), trace)
    return agent.run(q, releases or ["R1"], qid="q-t")


def test_preclassifier_cases() -> None:
    p = ag.preclassify("As of the old release, can a guest open a protected memo?")
    assert "as_of_r1" in p["time"] and p["roles"] == ["guest"]
    p = ag.preclassify("What happens if I make a memo PRIVATE after I've shared it?")
    assert p["live_hint"] is True
    assert ag.preclassify("Script 130 share creations in a row, how many succeed?")["live_hint"]
    assert not ag.preclassify("How do I invite a colleague into a Space?")["live_hint"]
    p = ag.preclassify("The docs say only I can read it, but an admin gets in. Why?")
    assert p["conflict_cue"] and "admin" in p["roles"]
    p = ag.preclassify("What changed since 0.30 for a space admin?")
    assert "changed" in p["time"] and "since" in p["time"] and p["roles"] == ["space_admin"]
    p = ag.preclassify("What is the colour of the badge?")
    assert p == {
        "time": [],
        "live_hint": False,
        "conflict_cue": False,
        "roles": [],
        "both_releases_hint": False,
    }
    assert ag.preclassify("Is it fixed now in the latest release?")["time"][:2] == ["now", "latest"]


def test_happy_path_renders_evidence_and_traces(dbp: Path, tmp_path: Path) -> None:
    fake = Fake([ROUND1, ENOUGH], good_answer())
    a = run(dbp, fake, trace=tmp_path / "tr")
    assert a.status == "answer" and a.calls == 3 and a.rounds == 1
    assert a.confidence == 0.95 and a.evidence_ids == [LIVE_PROT, SHARING]
    assert "Evidence:" in a.rendered and "Confidence: 0.95 | Release: R1" in a.rendered
    assert "ui |" in a.rendered and "docs |" in a.rendered
    steps = [json.loads(x) for x in (tmp_path / "tr" / "q-t.jsonl").read_text().splitlines()]
    kinds = [s["step"] for s in steps]
    assert kinds[0] == "pre" and kinds[-1] == "end" and kinds.count("llm") == 3
    assert any(s["step"] == "retrieve" and s["n_hits"] > 0 for s in steps)


def test_planner_prompt_hides_disabled_routes(dbp: Path) -> None:
    fake = Fake([ROUND1, ENOUGH], good_answer())
    a = run(dbp, fake, cfg=ag.config_from_name("no-graph"))
    first = fake.prompts[0]
    assert "- graph:" not in first and "graph (disabled in this run)" in first
    assert "live (not available" in first
    assert a.config == "no-graph" and not any(i.startswith("fact") for i in a.retrieved_ids)


def test_round_one_always_searches_crawl_rows_once(dbp: Path, tmp_path: Path) -> None:
    plan = {"routes": [{"route": "graph", "query": "protected memo guest"}]}
    run(dbp, Fake([plan, ENOUGH], good_answer()), trace=tmp_path / "tr")
    steps = [json.loads(x) for x in (tmp_path / "tr" / "q-t.jsonl").read_text().splitlines()]
    auto = [s for s in steps if s["step"] == "retrieve" and s.get("spec", {}).get("why") == "auto"]
    assert auto and auto[0]["spec"]["kinds"] == ["ui"] and auto[0]["n_hits"] > 0


def test_no_live_disables_only_the_live_route(dbp: Path) -> None:
    fake = Fake([ROUND1, ENOUGH], good_answer())
    run(dbp, fake, cfg=ag.config_from_name("no-live"))
    assert "live (disabled in this run)" in fake.prompts[0] and "- text:" in fake.prompts[0]


def test_query_time_observation_is_citable_without_being_stored(dbp: Path) -> None:
    def investigator(
        goal: str, role: str, release: str, mode: str, hints: Any = None
    ) -> dict[str, Any]:
        return {"observations": [{"source_id": f"live:{release}:r1:1",
                                  "text": "GET /api/v1/memos/<id> as bob -> 200"}],
                "error": None}  # fmt: skip

    plan = {"routes": [{"route": "live", "query": "bob reads protected memo", "role": "bob"}]}
    claims = [{"text": "Bob got 200 on a protected memo.", "evidence_ids": ["live:R1:r1:1"]}]
    agent = ag.Agent(Retriever(dbp, investigator=investigator),
                     Fake([plan, ENOUGH], good_answer(claims=claims)))  # fmt: skip
    a = agent.run("Can bob read it?", ["R1"], qid="q-t")
    assert a.evidence_ids == ["live:R1:r1:1"] and a.status == "answer"


def test_as_of_r1_serves_no_future_or_expired_fact(dbp: Path) -> None:
    plan = {"routes": [{"route": "graph", "query": "space memo visible protected rss feed"}]}
    a = run(dbp, Fake([plan, ENOUGH], good_answer()), releases=["R1"])
    assert a.served_facts
    ids = {f["fact_id"] for f in a.served_facts}
    assert 2 not in ids and {1, 3} <= ids


def test_validation_drops_bad_ids(dbp: Path) -> None:
    claims = [
        {"text": "Made up evidence id.", "evidence_ids": ["live:R1:pub:guest:made_up"]},
        {"text": "Wrong release for an R1 question.", "evidence_ids": [LIVE_R2]},
        {"text": "Real id but never shown to the model.", "evidence_ids": [CODE_B]},
        {"text": "No ids at all.", "evidence_ids": []},
    ]
    narrow = {"routes": [{"route": "text", "query": "signed-in"}]}
    a = run(dbp, Fake([narrow, ENOUGH], good_answer(claims=claims)))
    assert a.status == "unknown" and a.claims == []
    reasons = {r["reason"] for r in a.rejected}
    assert {"not_in_db", "wrong_release", "not_in_context", "no_valid_evidence_id"} <= reasons
    assert a.missing and a.confidence == 0.0


def test_low_confidence_claim_is_dropped(tmp_path: Path) -> None:
    p = build(tmp_path / "i.db")
    con = db.connect(p)
    db.add_source(
        con,
        source_id="issue:#9",
        release="R1",
        kind="issue",
        path="#9",
        title="protected memo guest rumour",
        text="protected memo guest rumour",
    )
    con.commit()
    con.close()
    plan = {"routes": [{"route": "text", "query": "rumour protected"}]}
    claims = [{"text": "Rumour in an issue.", "evidence_ids": ["issue:#9"]}]
    a = run(p, Fake([plan, ENOUGH], good_answer(claims=claims)))
    assert a.status == "unknown"
    assert any(r["reason"].startswith("confidence_0.5") for r in a.rejected)


def test_surviving_claim_keeps_valid_ids_only(dbp: Path) -> None:
    claims = [
        {
            "text": "In R1 a signed-in user can read PROTECTED memos.",
            "evidence_ids": [LIVE_PROT, "doc:R1:nope"],
        }
    ]
    a = run(dbp, Fake([ROUND1, ENOUGH], good_answer(claims=claims)))
    assert a.claims[0]["evidence_ids"] == [LIVE_PROT]
    assert {"id": "doc:R1:nope", "reason": "not_in_db"}.items() <= a.rejected[0].items()


def test_unsupported_answer_sentence_becomes_unknown(dbp: Path) -> None:
    line = "Signed-in users can read a protected memo. Admins may also delete every attachment."
    a = run(dbp, Fake([ROUND1, ENOUGH], good_answer(answer_line=line)))
    assert a.answer_line == "Signed-in users can read a protected memo." and a.rewritten_sentences == 1


def test_claims_and_ids_are_capped(dbp: Path) -> None:
    claims = [{"text": f"In R1 claim number {n} about protected memos.",
               "evidence_ids": [LIVE_PROT, SHARING]} for n in range(8)]  # fmt: skip
    a = run(dbp, Fake([ROUND1, ENOUGH], good_answer(claims=claims)))
    assert len(a.claims) == ag.MAX_CLAIMS
    subs = ["who can open it", "can a visitor", "what about the admin"]
    b = run(dbp, Fake([ROUND1, ENOUGH], good_answer(claims=claims, sub_questions=subs)))
    assert len(b.claims) == ag.MAX_CLAIMS_MULTI
    two = run(dbp, Fake([ROUND1, ENOUGH], good_answer(claims=claims, sub_questions=subs[:2])))
    assert len(two.claims) == ag.MAX_CLAIMS  # two parts keep the old cap


def test_answer_prompt_asks_for_sub_questions_first() -> None:
    from brain.pack import Packed

    p = ag.answer_prompt("q?", ["R1"], {}, Packed("[x] ev", [], [], 1, 10))
    assert '"sub_questions"' in p and "at least one claim for each" in p


def test_unknown_answer_line_is_not_rewritten(dbp: Path) -> None:
    ans = good_answer(status="unknown", claims=[], answer_line="Nothing covers the badge colour.",
                      missing=["badge colour"])  # fmt: skip
    a = run(dbp, Fake([ROUND1, ENOUGH], ans))
    assert "unknown." not in a.rendered and a.rewritten_sentences == 0


def test_equal_rank_conflict_forces_ask_human(dbp: Path) -> None:
    plan = {"routes": [{"route": "graph", "query": "private memo admin"}]}
    claims = [
        {"text": "In R1 the code lets an admin read a private memo.", "evidence_ids": [CODE_A]}
    ]
    a = run(dbp, Fake([plan, ENOUGH], good_answer(claims=claims, answer_line="Yes, an admin can.")))
    assert a.status == "ask_human" and a.behaviour == "ask_human"
    assert "A" in a.ab_question or "?" in a.ab_question
    assert "admin read of private memo" in a.conflict_note
    assert "I need a human" in a.rendered and "Question:" in a.rendered


def test_model_ask_human_needs_an_equal_rank_pair(dbp: Path) -> None:
    plan = {"routes": [{"route": "text", "query": "protected signed-in memo"}]}
    one = good_answer(status="ask_human", ab_question="A or B?")
    a = run(dbp, Fake([plan, ENOUGH], one))
    assert a.status == "answer"  # only one source type among its claims, so no pair
    pair = good_answer(
        status="ask_human",
        ab_question="A: yes, B: no?",
        claims=[
            {"text": "Source one says yes for R1 memos.", "evidence_ids": [LIVE_PROT]},
            {"text": "Source two says no for R1 memos.", "evidence_ids": [LIVE_PROT]},
        ],
    )
    b = run(dbp, Fake([plan, ENOUGH], pair))
    assert b.status == "ask_human" and b.ab_question == "A: yes, B: no?"


def test_provable_absence_is_reported_as_looked(dbp: Path) -> None:
    plan = {"routes": [{"route": "graph", "query": "create a space ui exists"}]}
    ans = good_answer(
        status="unknown",
        answer_line="Spaces do not exist in R1.",
        claims=[{"text": "I looked and it is not there in R1.", "evidence_ids": ["probe:1"]}],
    )
    a = run(dbp, Fake([plan, ENOUGH], ans))
    assert a.status == "unknown" and a.absent_probe_ids == ["probe:1"]
    assert a.rendered.startswith("I looked and it is not there in R1")
    assert "probe |" in a.rendered


def test_never_looked_is_distinct_from_absent(dbp: Path) -> None:
    ans = good_answer(status="unknown", answer_line="", claims=[], missing=["badge colour"])
    a = run(dbp, Fake([ROUND1, ENOUGH], ans), q="What colour is the badge?")
    assert a.status == "unknown" and a.absent_probe_ids == []
    assert a.rendered.startswith("I don't know.") and "Missing: badge colour" in a.rendered


def test_unparseable_answer_and_plan_fall_back(dbp: Path) -> None:
    fake = Fake([], "not json at all")
    fake.plans = []
    calls: list[str] = []

    def llm(prompt: str, system: str) -> str:
        calls.append(prompt)
        return "oops" if "EVIDENCE." not in prompt else "still not json"

    a = ag.Agent(Retriever(dbp), llm, ag.Config()).run("protected memo guest", ["R1"], "q-x")
    assert a.status == "unknown" and "no valid JSON" in a.missing[0]
    assert a.rounds == 1  # default graph+text routes ran after the failed plan


def test_two_release_question_queries_both(dbp: Path) -> None:
    plan = {"routes": [{"route": "text", "query": "memo"}]}
    ans = good_answer(
        claims=[
            {"text": "In R1 bob got 200 on a protected memo.", "evidence_ids": [LIVE_PROT]},
            {
                "text": "In R2 a non-member got 403 on a space memo.",
                "evidence_ids": [LIVE_R2, DOC_R2],
            },
        ]
    )
    a = run(dbp, Fake([plan, ENOUGH], ans), releases=["R1", "R2"])
    assert a.status == "answer" and len(a.claims) == 2
    assert "Release: R1, R2" in a.rendered


def test_rendered_output_never_contains_a_raw_token(dbp: Path) -> None:
    con = db.connect(dbp)
    db.add_source(
        con,
        source_id="ui:R1:pub:guest:tok",
        release="R1",
        kind="ui",
        path="x",
        title="tok memo",
        text="GET /file?share_token=SECRETabc999 memo -> 200",
    )
    con.commit()
    con.close()
    plan = {"routes": [{"route": "text", "query": "tok memo file"}]}
    claims = [
        {"text": "In R1 the file link answered 200.", "evidence_ids": ["ui:R1:pub:guest:tok"]}
    ]
    a = run(dbp, Fake([plan, ENOUGH], good_answer(claims=claims)))
    assert "SECRETabc999" not in a.rendered and "SECRETabc999" not in json.dumps(a.to_json())


def test_live_from_missing_builds_the_goal_from_the_missing_list() -> None:
    specs = [{"route": "live", "query": "something else", "role": "bob"},
             {"route": "text", "query": "kept"}]  # fmt: skip
    out = ag.live_from_missing(specs, ["bob edits the comment", "bob deletes it"])
    assert out[1] == specs[1] and out[0]["role"] == "bob"
    assert "bob edits the comment; bob deletes it" in out[0]["query"]
    assert "something else" not in out[0]["query"]
    assert [s["route"] for s in ag.live_from_missing(specs, [])] == ["text"]
    assert ag.live_from_missing("junk", ["x"]) == []


def test_planner_is_told_the_live_budget() -> None:
    args = ("q", ["R1"], {}, ["graph", "live"], {}, 2, 3, "view", [])
    assert "used up" in ag.planner_prompt(*args, live_left=0)
    assert "one more live investigation" in ag.planner_prompt(*args, live_left=1)
    assert "2 live investigation(s) available" in ag.planner_prompt(
        "q", ["R1"], {}, ["graph", "live"], {}, 1, 3, "", [], live_left=2
    )
    no_live = ag.planner_prompt("q", ["R1"], {}, ["graph"], {}, 2, 3, "v", [], live_left=0)
    assert "LIVE BUDGET" not in no_live


def test_procedure_question_always_gets_an_image_call_in_round_one(
    dbp: Path, tmp_path: Path
) -> None:
    assert ag.is_procedure("On 0.31, how do I invite a colleague into a Space we made?")
    assert ag.is_procedure("Where exactly is that setting?")
    assert not ag.is_procedure("Who can open a protected memo?")

    def routes(q: str, tr: str) -> list[str]:
        run(dbp, Fake([ROUND1, ENOUGH], good_answer()), trace=tmp_path / tr, q=q)
        steps = [json.loads(x) for x in (tmp_path / tr / "q-t.jsonl").read_text().splitlines()]
        return [s["spec"]["route"] for s in steps if s["step"] == "retrieve"]

    assert "image" in routes("How do I give bob a link to a memo?", "a")
    assert "image" not in routes("Who can read a protected memo?", "b")
    own = {"routes": [{"route": "image", "query": "share link"}]}
    run(dbp, Fake([own, ENOUGH], good_answer()), trace=tmp_path / "c",
        q="How do I share a memo?")  # fmt: skip
    steps = [json.loads(x) for x in (tmp_path / "c" / "q-t.jsonl").read_text().splitlines()]
    assert [s["spec"]["route"] for s in steps if s["step"] == "retrieve"].count("image") == 1


def test_retriever_keeps_the_investigations_for_ask_learn(dbp: Path) -> None:
    def investigator(
        goal: str, role: str, release: str, mode: str, hints: Any = None
    ) -> dict[str, Any]:
        return {"observations": [], "error": None, "investigation": f"inv-{release}"}

    plan = {"routes": [{"route": "live", "query": "try it", "role": "bob"}]}
    r = Retriever(dbp, investigator=investigator)
    agent = ag.Agent(r, Fake([plan, ENOUGH, plan, ENOUGH], good_answer()))
    agent.run("Try it as bob", ["R1", "R2"], qid="q-t")
    assert r.investigations == ["inv-R1", "inv-R2"]
    agent.run("Try it again", ["R1"], qid="q-t")
    assert r.investigations == ["inv-R1"]  # reset per question


def test_live_runs_twice_at_most_and_the_second_goal_comes_from_missing(dbp: Path) -> None:
    goals: list[str] = []

    def investigator(
        goal: str, role: str, release: str, mode: str, hints: Any = None
    ) -> dict[str, Any]:
        goals.append(goal)
        return {"observations": [], "error": None}

    live = {"route": "live", "query": "try it", "role": "bob"}
    r1 = {"routes": [live, {"route": "live", "query": "again", "role": "bob"}]}
    again = {"have_enough": False, "missing": ["bob deletes it"], "next_routes": [live]}
    third = {"have_enough": False, "missing": ["more"],
             "next_routes": [{**live, "query": "third"}]}  # fmt: skip
    fake = Fake([r1, again, third], good_answer())
    agent = ag.Agent(Retriever(dbp, investigator=investigator), fake)
    agent.run("Try it as bob", ["R1"], qid="q-t")
    assert goals == ["try it", "Find out, trying each step: bob deletes it"]
    assert "LIVE BUDGET: used up" in fake.prompts[2]
