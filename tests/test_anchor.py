from __future__ import annotations

import json
from pathlib import Path

import pytest
from fixture_db import build
from test_agent import ENOUGH, ROUND1, Fake, good_answer

from brain import agent as ag
from brain import anchor
from brain.retrieve import Retriever


@pytest.fixture()
def dbp(tmp_path: Path) -> Path:
    return build(tmp_path / "a.db")


def names(q: str) -> list[str]:
    return [m.name for m in anchor.match_entities(q)]


def test_exact_alias_and_plural() -> None:
    ms = anchor.match_entities("Who can open a shared memo link?")
    assert any(m.name == "share link" and m.kind == "exact" for m in ms)
    assert "private memo" in names("Can bob read a private memos list?")


def test_fuzzy_needs_two_shared_tokens_and_threshold() -> None:
    ms = anchor.match_entities("When does the expiry of a share end?")
    fuzzy = [m for m in ms if m.kind == "fuzzy"]
    assert all(m.score >= anchor.FUZZY_JACCARD for m in fuzzy)
    assert any(m.name == "share link expiry" for m in ms)
    # one shared word is never a fuzzy match
    assert not [m for m in anchor.match_entities("the weather is nice") if m.kind == "fuzzy"]


def test_inner_exact_span_dropped() -> None:
    ms = names("Can a guest read a private memo?")
    assert "private memo" in ms and "memo" not in ms


def test_no_entity_no_hits(dbp: Path) -> None:
    r = Retriever(dbp)
    res = anchor.anchor_hits(r, "what colour is the badge", ["R1"])
    assert res.entities == [] and res.hits == []


def test_release_scope() -> None:
    assert anchor.release_scope("in the old release?", ["R1", "R2"]) == ["R1"]
    assert anchor.release_scope("0.30 versus 0.31", ["R1", "R2"]) == ["R1", "R2"]
    assert anchor.release_scope("in the new release?", ["R1"]) == ["R1"]
    assert anchor.release_scope("anything", ["R1", "R2"]) == ["R1", "R2"]


def test_anchor_facts_follow_release_validity(dbp: Path) -> None:
    r = Retriever(dbp)
    r1 = anchor.anchor_hits(r, "Can a guest read a protected memo?", ["R1"])
    facts = [h for h in r1.hits if h.kind == "fact"]
    assert {h.meta["fact_id"] for h in facts} >= {1}
    r2 = anchor.anchor_hits(r, "Can a guest read a protected memo?", ["R2"])
    assert 1 not in {h.meta["fact_id"] for h in r2.hits if h.kind == "fact"}  # retired at R1


def test_no_graph_adds_no_facts_and_no_memory_hides_corrections(dbp: Path) -> None:
    r = Retriever(dbp)
    res = anchor.anchor_hits(r, "private memo admin", ["R1"], graph=False)
    assert not [h for h in res.hits if h.kind == "fact"]
    on = anchor.anchor_hits(r, "What does a private memo need?", ["R1"])
    assert 6 in {h.meta["fact_id"] for h in on.hits if h.kind == "fact"}
    off = anchor.anchor_hits(Retriever(dbp, memory=False), "What does a private memo need?", ["R1"])
    assert 6 not in {h.meta["fact_id"] for h in off.hits if h.kind == "fact"}


def test_agent_with_anchor_adds_items_and_prompts_unchanged(dbp: Path, tmp_path: Path) -> None:
    q = "Can a member read a protected memo?"
    plain = Fake([ROUND1, ENOUGH], good_answer())
    a0 = ag.Agent(Retriever(dbp), plain, ag.Config()).run(q, ["R1"], qid="q-a")
    fake = Fake([ROUND1, ENOUGH], good_answer())
    cfg = ag.Config(entity_anchor=True)
    a1 = ag.Agent(Retriever(dbp), fake, cfg, tmp_path / "tr").run(q, ["R1"], qid="q-b")
    assert a0.anchor_items == 0 and a1.anchor_items > 0
    assert a1.calls == a0.calls
    assert fake.prompts[0] == plain.prompts[0]  # the planner's first prompt does not change
    steps = [json.loads(x) for x in (tmp_path / "tr" / "q-b.jsonl").read_text().splitlines()]
    assert any(s["step"] == "anchor" for s in steps)


def test_config_from_name_keeps_ablations() -> None:
    c = ag.config_from_name("no-graph", entity_anchor=True)
    assert c.no_graph and c.entity_anchor and c.name == "no-graph"
    assert not ag.config_from_name("full").entity_anchor
