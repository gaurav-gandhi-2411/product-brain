from __future__ import annotations

from brain import precheck


def kinds(claim: str) -> list[tuple[str, str]]:
    return [(x.kind, x.text) for x in precheck.extract_literals(claim)]


def test_extract_literal_classes() -> None:
    c = "On 0.31 a non-member gets 403 for a PRIVATE memo; set `expireTime` via /api/v1/memos/<id>/shares."
    got = kinds(c)
    assert ("release", "0.31") in got
    assert ("status", "403") in got
    assert ("enum", "PRIVATE") in got
    assert ("name", "expireTime") in got
    assert ("path", "/api/v1/memos/<id>/shares") in got
    assert kinds("MEMOS_INSTANCE_URL is empty") == [("name", "MEMOS_INSTANCE_URL")]
    assert kinds("a reply takes 130 characters") == []  # a count is not a status


def test_release_alone_is_not_prechecked() -> None:
    claim = "On 0.30 a share link needs no login."
    assert not precheck.is_prechecked(claim)
    assert precheck.precheck(claim, "On 0.30 share links work") is None


def test_all_literals_must_appear() -> None:
    claim = "On 0.30 an anonymous request gets 401."
    assert precheck.precheck(claim, "On 0.30 a visitor gets 401 from the API.") == "yes"
    assert precheck.precheck(claim, "On 0.30 a visitor gets 403.") == "no"
    assert precheck.precheck(claim, "A visitor gets 401 here.") == "no"  # release missing
    assert precheck.precheck(claim, "On 0.30 a visitor gets 4011") == "no"  # not a word match


def test_names_and_paths_match_normalised() -> None:
    assert precheck.precheck("Send `expireTime` in the body.", "pass expire_time as a field") == "yes"
    assert precheck.precheck("Set `expireTime`.", "nothing about it") == "no"
    claim = "Call POST /api/v1/memos/<id>/shares to create it."
    assert precheck.precheck(claim, "POST /api/v1/memos/42/shares creates a link") == "yes"
    assert precheck.precheck(claim, "POST /api/v1/memos/42/reactions") == "no"


def test_enum_is_case_insensitive_on_word_boundaries() -> None:
    assert precheck.precheck("The default is PRIVATE.", "the default is private") == "yes"
    assert precheck.precheck("The default is PRIVATE.", "the default is privately set") == "no"


def test_negation_sends_claim_to_judges() -> None:
    # negation in the claim before a literal
    assert precheck.precheck("The API does not answer 200 here.", "it answers 200") is None
    # negation in the answer before the literal, so presence proves nothing
    assert precheck.precheck("The API answers 401.", "it is not 401 but 403") is None
    assert precheck.precheck("The API answers 401.", "it never gives 401") is None
    # a missing literal needs no negation test
    assert precheck.precheck("The API answers 401.", "it gives 403") == "no"
    # a cue far from the literal does not matter
    assert precheck.precheck("The API answers 401.", "no one is surprised, in the end it answers 401") == "yes"
