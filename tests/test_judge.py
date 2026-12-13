from __future__ import annotations

from brain import judge

Q = {
    "question": "Can anyone read it?",
    "gold_answer": "Only signed-in users.",
    "expected_behavior": "answer",
}


def test_parse_verdict_strict_and_fenced() -> None:
    ok = judge.parse_verdict('```json\n{"verdict": "Partial", "reason": "misses\\n401"}\n```')
    assert ok == ("partial", "misses 401")
    assert judge.parse_verdict('{"verdict": "maybe", "reason": "x"}') is None
    assert judge.parse_verdict("correct") is None
    assert judge.parse_verdict("[1]") is None


def test_judge_answer_retries_once_then_gives_up() -> None:
    calls: list[str] = []

    def bad(p: str) -> str:
        calls.append(p)
        return "no json"

    assert judge.judge_answer(bad, "p") is None
    assert len(calls) == 2 and calls[0] != calls[1]
    replies = iter(["oops", '{"verdict": "wrong", "reason": "r"}'])
    assert judge.judge_answer(lambda p: next(replies), "p") == ("wrong", "r")


def test_clean_answer_drops_evidence_confidence_and_ids() -> None:
    rendered = (
        "Yes, see (doc:R2:usage/sharing.mdx#levels) and issue:#12.\n"
        'Evidence:\n- doc | x | R2 | "q"  (doc:R2:a.mdx#b)\n'
        "Confidence: 0.70 | Release: R2\nConflict: docs differ."
    )
    out = judge.clean_answer(rendered)
    assert "Evidence" not in out and "Confidence" not in out and "doc:R2" not in out
    assert "Conflict: docs differ." in out and "[source]" in out


def test_prompt_is_blind() -> None:
    p = judge.build_prompt(Q, "An answer.")
    for leak in ("m6_", "no-graph", "full", "citation"):
        assert leak not in p
    assert "Only signed-in users." in p and "An answer." in p


def test_kappa_on_toy_table() -> None:
    pairs = [("correct", "correct")] * 4 + [("wrong", "wrong")] * 4
    assert judge.cohen_kappa(pairs) == 1.0
    mixed = [("correct", "correct")] * 3 + [
        ("correct", "wrong"),
        ("wrong", "correct"),
        ("wrong", "wrong"),
    ]
    # po = 4/6; pa(correct)=4/6 pb(correct)=4/6 -> pe = 4/9 + 1/9 = 5/9; kappa = (2/3-5/9)/(4/9)
    assert judge.cohen_kappa(mixed) == 0.25
    assert judge.cohen_kappa([]) is None
    assert judge.cohen_kappa([("correct", "correct")] * 3) is None  # pe = 1, undefined


def test_consensus_rules() -> None:
    assert judge.consensus("abstained_correctly", "correct") == "correct"
    assert judge.consensus("abstained_wrongly", "wrong") == "wrong"
    assert judge.consensus("correct", "partial") == "disputed"
    assert judge.consensus(None, "correct") == "unjudged"
    assert judge.CREDIT["disputed"] == 0.5


def test_config_order_is_deterministic_and_varies() -> None:
    cfgs = ["a", "b", "c", "d", "e"]
    assert judge.config_order("q-001", cfgs) == judge.config_order("q-001", list(reversed(cfgs)))
    orders = {tuple(judge.config_order(f"q-{i:03d}", cfgs)) for i in range(20)}
    assert len(orders) > 1


def test_calibrate_agreement_flags() -> None:
    items = [
        {"question_id": "q-1", "expected_verdict": "correct", "candidate_answer": "a"},
        {"question_id": "q-1", "expected_verdict": "incorrect", "candidate_answer": "b"},
    ]
    fake = lambda p: '{"verdict": "correct", "reason": "r"}'
    got = judge.calibrate(fake, items, {"q-1": Q})
    assert [g["agrees"] for g in got] == [True, False]
