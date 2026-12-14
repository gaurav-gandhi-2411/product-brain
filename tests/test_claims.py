from __future__ import annotations

from pathlib import Path

import pytest

from brain import claims, judge


def test_kappa_binary_known_values() -> None:
    # 10 pairs: agree on 8 (5 yes-yes, 3 no-no), split 1 and 1. po=0.8, pe=0.6*0.6+0.4*0.4=0.52
    pairs = [(True, True)] * 5 + [(False, False)] * 3 + [(True, False), (False, True)]
    assert claims.cohen_kappa_binary(pairs) == round((0.8 - 0.52) / (1 - 0.52), 3)
    assert claims.raw_agreement(pairs) == 0.8
    assert claims.cohen_kappa_binary([(True, True)] * 4) is None  # no variance, undefined
    assert claims.cohen_kappa_binary([]) is None


def test_bootstrap_is_deterministic_and_brackets_the_mean() -> None:
    vals = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0]
    a = claims.bootstrap_ci(vals)
    assert a == claims.bootstrap_ci(vals)
    assert a is not None
    lo, hi = a
    assert lo <= sum(vals) / len(vals) <= hi
    assert claims.bootstrap_ci([1.0, 1.0, 1.0]) == (1.0, 1.0)
    assert claims.bootstrap_ci([]) is None


def test_mcnemar_exact_known_table() -> None:
    assert claims.mcnemar_exact(0, 0) == 1.0
    assert claims.mcnemar_exact(0, 5) == pytest.approx(2 / 32)
    assert claims.mcnemar_exact(1, 5) == pytest.approx(2 * 7 / 64)
    assert claims.mcnemar_exact(3, 3) == 1.0  # capped at 1
    assert claims.mcnemar_exact(5, 1) == claims.mcnemar_exact(1, 5)


def test_paired_counts_and_flips() -> None:
    def r(c: bool | None) -> dict[str, object]:
        return {"correct": c}

    base = {"a": r(True), "b": r(True), "c": r(False), "d": r(False), "e": r(None)}
    other = {"a": r(True), "b": r(False), "c": r(True), "d": r(False), "f": r(True)}
    p = claims.paired(base, other)
    assert (p["n"], p["both_correct"], p["both_wrong"]) == (4, 1, 1)
    assert (p["full_only"], p["ablated_only"]) == (1, 1)
    assert p["flipped_down"] == ["b"] and p["flipped_up"] == ["c"]
    assert p["p"] == 1.0


def test_frozen_hash_refusal(tmp_path: Path) -> None:
    f = tmp_path / "gold_claims.yaml"
    f.write_bytes(b"claims:\r\n  - id: q-1\r\n")
    h = tmp_path / "FROZEN_CLAIMS"
    h.write_text(claims.frozen_hash(f), encoding="utf-8")
    assert claims.verify_frozen(f, h) == claims.frozen_hash(f)
    # CRLF and LF checkouts hash the same
    f.write_bytes(b"claims:\n  - id: q-1\n")
    assert claims.verify_frozen(f, h)
    f.write_bytes(b"claims:\n  - id: q-2\n")
    with pytest.raises(claims.ClaimsFrozenError):
        claims.verify_frozen(f, h)
    with pytest.raises(claims.ClaimsFrozenError):
        claims.rescore([], "full", claims_path=f, hash_path=h)  # refuses before reading runs


def test_repo_claims_file_matches_recorded_hash() -> None:
    assert claims.verify_frozen()


def test_det_unknown_checks() -> None:
    missing = ["a view count or access log field on MemoShare", "documentation of share analytics"]
    good = "I don't know. Nothing records a view count or access log field for a share link."
    assert claims.check_unknown(good, missing) == {"unknown_stated": True, "missing_named": True}
    bad = "Yes, the owner can see a list of visitors in settings."
    assert claims.check_unknown(bad, missing) == {"unknown_stated": False, "missing_named": False}
    only_refuses = "I cannot determine that."
    assert claims.check_unknown(only_refuses, missing)["missing_named"] is False


def test_det_change_needs_both_releases() -> None:
    gold = [
        "As of 0.30 yes: /explore/rss.xml serves public memos in a feed.",
        "In 0.31 built-in RSS was removed: both URLs return 404.",
    ]
    ok = "In 0.30 public memos are served at explore rss.xml; in 0.31 the RSS URLs return 404."
    assert claims.check_change(ok, gold) == {"both_values": True}
    one = "In 0.30 public memos are served at explore rss.xml as a feed."
    assert claims.check_change(one, gold) == {"both_values": False}
    no_content = "0.30 and 0.31 differ."
    assert claims.check_change(no_content, gold) == {"both_values": False}


def test_det_conflict_and_release() -> None:
    assert claims.check_conflict("Conflict: the docs say X but the code does Y.")[
        "conflict_flagged"
    ]
    assert claims.check_conflict("The sources disagree.")["conflict_flagged"]
    assert not claims.check_conflict("Yes, it works.")["conflict_flagged"]
    assert claims.check_release("What happens on 0.31?", "In Memos 0.31.0 it is 403.") == {
        "release_stated": True
    }
    assert claims.check_release("What happens on 0.31?", "It is 403.") == {"release_stated": False}
    assert claims.check_release("What happens?", "It is 403.") == {}


def test_det_checks_dispatch_and_locators() -> None:
    q = {"question": "On 0.30 can I?", "missing": ["a password field"]}
    det = {"ids_exist": 1.0, "release_ok": 1.0}
    out = claims.det_checks(q, "unknown", [], "No password option in 0.30.", det)
    assert set(out) == {"unknown_stated", "missing_named", "release_stated", "locators_valid"}
    assert out["locators_valid"] is True
    out = claims.det_checks(q, "live", [], "x", {"ids_exist": 1.0, "release_ok": 0.0})
    assert out["locators_valid"] is False
    assert claims.det_checks(q, "live", [], "x", None)["locators_valid"] is None


def test_parse_present_and_prompt_is_blind() -> None:
    assert claims.parse_present('```json\n{"present": "Yes", "reason": "x"}\n```') == "yes"
    assert claims.parse_present('{"present": "maybe"}') is None
    assert claims.parse_present("no json") is None
    p = claims.build_claim_prompt("Q?", "the claim", "the answer")
    assert "Q?" in p and "the claim" in p and "the answer" in p
    assert "gold" not in p.lower() and "haiku" not in p.lower()


def test_judge_claim_retries_once() -> None:
    replies = iter(["garbage", '{"present": "no", "reason": "x"}'])
    assert claims.judge_claim(lambda _p: next(replies), "p") == "no"
    assert claims.judge_claim(lambda _p: "garbage", "p") is None


def test_consensus_fraction_and_threshold() -> None:
    assert claims.claim_consensus("yes", "yes") == 1.0
    assert claims.claim_consensus("no", "no") == 0.0
    assert claims.claim_consensus("yes", "no") == 0.5
    assert claims.claim_consensus(None, "no") is None
    per = {"haiku": ["yes", "yes", "no", None], "qwen": ["yes", "no", "no", "yes"]}
    r = claims.answer_result(per)
    assert r["consensus"] == [1.0, 0.5, 0.0, None]
    assert r["fraction"] == pytest.approx(0.5)
    assert r["correct"] is False and r["n_disputed"] == 1 and r["n_judged"] == 3
    assert r["judge_fraction"]["haiku"] == pytest.approx(2 / 3)
    assert claims.is_correct(0.7) is True and claims.is_correct(0.69) is False
    assert claims.is_correct(None) is None


def test_agreement_counts_pairs() -> None:
    per = {"haiku": ["yes", "no", None], "qwen": ["yes", "yes", "no"]}
    res = {"cfg": {"q": claims.answer_result(per)}}
    a = claims.agreement(res)
    assert a["claim_pairs"] == 2 and a["claim_raw"] == 0.5
    assert a["answer_pairs"] == 1


def test_judge_config_order_is_reused() -> None:
    assert judge.config_order("q-1", ["a", "b", "c"]) == judge.config_order("q-1", ["c", "b", "a"])
