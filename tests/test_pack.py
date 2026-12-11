from __future__ import annotations

from brain import pack as pk
from brain.pack import Item, est_tokens, pack


def test_est_tokens() -> None:
    assert est_tokens("") == 0
    assert est_tokens("abcd") == 1
    assert est_tokens("abcde") == 2


def test_rank_facts_then_procedures_then_evidence() -> None:
    items = [
        Item("snippet", "evidence", ["doc:R1:a"], 0.9),
        Item("proc", "procedure", ["proc:1"], 0.1),
        Item("fact low", "fact", ["live:R1:x"], 0.2),
        Item("fact high", "fact", ["live:R1:y"], 0.9),
    ]
    p = pack(items, 1000)
    assert [i.text for i in p.kept] == ["fact high", "fact low", "proc", "snippet"]
    assert "[live:R1:y] fact high" in p.text


def test_budget_is_hard_and_drops_are_logged() -> None:
    items = [Item("x" * 400, "fact", [f"live:R1:{n}"], 1.0 - n / 10) for n in range(5)]
    p = pack(items, 250)
    assert p.tokens <= 250
    assert len(p.kept) == 2
    assert {d["reason"] for d in p.dropped} == {"over_budget"}
    assert next(d["source_ids"] for d in p.dropped) == ["live:R1:2"]


def test_low_rank_loses_to_facts_under_pressure() -> None:
    items = [Item("e" * 300, "evidence", ["doc:R1:e"], 5.0), Item("f" * 300, "fact", ["f:1"])]
    p = pack(items, 90)
    assert next(i.kind for i in p.kept) == "fact"
    assert p.tokens <= 90


def test_evidence_truncated_when_nearly_fits_and_duplicates_dropped() -> None:
    items = [
        Item("a" * 1000, "evidence", ["doc:R1:a"]),
        Item("a" * 1000, "evidence", ["doc:R1:a"]),
    ]
    p = pack(items, 100)
    assert p.tokens <= 100
    reasons = sorted(d["reason"] for d in p.dropped)
    assert reasons == ["duplicate", "truncated_to_fit"]
    assert p.text.endswith("...")


def test_masks_tokens_in_packed_text() -> None:
    p = pack([Item("GET /file?share_token=abcDEF123456", "evidence", ["live:R1:z"])], 100)
    assert "abcDEF123456" not in p.text
    assert "<share-token>" in p.text


def test_budget_constants() -> None:
    assert (pk.BUDGET_ANSWER, pk.BUDGET_TEST_AUTHOR, pk.BUDGET_TRIAGE_PER_REPORT) == (
        6000,
        3000,
        1500,
    )
