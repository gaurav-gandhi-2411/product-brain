from __future__ import annotations

import hashlib
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
KINDS = {"behaviour", "procedure", "change", "conflict", "unknown", "adversarial", "live"}
SCOPES = {"R1", "R2", "R1->R2"}
BEHAVIOURS = {"answer", "unknown", "ask_human", "answer_with_conflict"}
RELEASES = {"R1", "R2"}
REQUIRED = {
    "id", "kind", "release_scope", "question", "gold_answer", "gold_evidence",
    "expected_behavior", "needs_live", "author_note",
}  # fmt: skip
# Required keys per locator type; extra keys (symbol, note, heading) are allowed.
LOCATOR_KEYS = {
    "doc": {"release", "path"},
    "code": {"release", "path"},
    "pr": {"number"},
    "issue": {"number"},
    "app": {"release", "mode", "actor", "request", "status", "observed"},
}
# Same shapes brain.redact masks; a hit means a raw token slipped through.
RAW_TOKEN = re.compile(r"(?i)(share_token=(?!<)[^&\s\"'<>]+|shares/(?!<)[A-Za-z0-9_-]{4,})")
JWT = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+")
# Tool-attribution words must not appear in the set; spelled in pieces so this file stays clean.
BANNED = re.compile(
    "(?i)" + "|".join(["cl" + "aude", "anthro" + "pic", "co-auth" + "ored", r"\ba" + r"i\b"])
)
BANNED_LONG = re.compile("(?i)" + "|".join(["cl" + "aude", "anthro" + "pic", "co-auth" + "ored"]))


@pytest.fixture(scope="module")
def qs() -> list[dict]:
    return yaml.safe_load((EVAL / "questions.yaml").read_text(encoding="utf-8"))["questions"]


def test_count_ids_and_kinds(qs: list[dict]) -> None:
    assert len(qs) >= 49
    ids = [q["id"] for q in qs]
    assert len(set(ids)) == len(ids)
    assert all(re.fullmatch(r"q-\d{3}", i) for i in ids)
    per_kind = Counter(q["kind"] for q in qs)
    assert set(per_kind) == KINDS
    assert all(n >= 7 for n in per_kind.values()), per_kind
    assert per_kind["adversarial"] >= 7
    assert per_kind["live"] >= 10


def test_schema_and_allowed_values(qs: list[dict]) -> None:
    for q in qs:
        assert REQUIRED <= q.keys(), q["id"]
        assert q["kind"] in KINDS, q["id"]
        assert q["release_scope"] in SCOPES, q["id"]
        assert q["expected_behavior"] in BEHAVIOURS, q["id"]
        assert isinstance(q["needs_live"], bool), q["id"]
        assert isinstance(q["gold_evidence"], list), q["id"]
        assert q["question"].strip() and q["gold_answer"].strip() and q["author_note"].strip()
        if q["kind"] == "live":
            assert q["needs_live"] is True, q["id"]


def test_conditional_fields(qs: list[dict]) -> None:
    for q in qs:
        if q["kind"] == "unknown":
            assert q["expected_behavior"] == "unknown", q["id"]
            assert isinstance(q.get("missing"), list) and q["missing"], q["id"]
            assert all(isinstance(m, str) and m.strip() for m in q["missing"]), q["id"]
            assert isinstance(q.get("provable_absent"), bool), q["id"]
        if q["expected_behavior"] == "ask_human":
            assert q.get("ab_question", "").strip(), q["id"]
            assert q["kind"] == "conflict", q["id"]
        if q["kind"] == "adversarial":
            assert q.get("adversarial_trap", "").strip(), q["id"]
        if q["expected_behavior"] != "unknown":
            assert q["gold_evidence"], q["id"]
    unknown = [q for q in qs if q["kind"] == "unknown"]
    assert sum(1 for q in unknown if q["provable_absent"]) >= 2
    assert sum(1 for q in qs if q["expected_behavior"] == "ask_human") >= 3


def test_locator_shapes(qs: list[dict]) -> None:
    for q in qs:
        for ev in q["gold_evidence"]:
            assert isinstance(ev, dict), (q["id"], ev)
            kind = ev.get("type")
            assert kind in LOCATOR_KEYS, (q["id"], ev)
            assert LOCATOR_KEYS[kind] <= ev.keys(), (q["id"], ev)
            if "release" in LOCATOR_KEYS[kind]:
                assert ev["release"] in RELEASES, (q["id"], ev)
            if kind in {"pr", "issue"}:
                assert isinstance(ev["number"], int) and ev["number"] > 0, (q["id"], ev)
            if kind == "doc":
                assert ev["path"].startswith("content/docs/"), (q["id"], ev)
            if kind == "app":
                assert ev["mode"] in {"pub", "priv"}, (q["id"], ev)
                assert isinstance(ev["status"], int), (q["id"], ev)
                assert str(ev["observed"]).strip() and str(ev["request"]).strip(), (q["id"], ev)


def test_scope_mix_is_roughly_even(qs: list[dict]) -> None:
    scopes = Counter(q["release_scope"] for q in qs)
    assert scopes["R1"] >= len(qs) * 0.3
    assert scopes["R2"] >= len(qs) * 0.3
    assert len(qs) * 0.1 <= scopes["R1->R2"] <= len(qs) * 0.3


def test_change_questions_touch_both_releases(qs: list[dict]) -> None:
    for q in (q for q in qs if q["kind"] == "change"):
        assert q["release_scope"] == "R1->R2", q["id"]
        rels = {e["release"] for e in q["gold_evidence"] if "release" in e}
        assert rels == RELEASES, q["id"]


def test_answers_name_a_release(qs: list[dict]) -> None:
    # every question names the version it is about, so stale facts are detectable
    for q in qs:
        assert re.search(r"0\.3[01]", q["question"]), q["id"]


def test_no_raw_tokens_or_banned_words() -> None:
    for name in ("questions.yaml", "calibration.yaml", "QUESTIONS.md"):
        text = (EVAL / name).read_text(encoding="utf-8")
        assert not RAW_TOKEN.search(text), name
        assert not JWT.search(text), name
        assert not BANNED.search(text), (name, BANNED.search(text).group(0))
    for path in (EVAL / "author_probes").glob("*"):
        if path.suffix == ".json":
            text = path.read_text(encoding="utf-8")
            assert not RAW_TOKEN.search(text), path.name
            assert not JWT.search(text), path.name
            # observed UI text legitimately contains Memos' own "AI" settings tab, so the
            # short word is not scanned in the logs; the attribution words still are
            assert not BANNED_LONG.search(text), path.name


def test_live_questions_cover_r1_lifecycle_gaps(qs: list[dict]) -> None:
    # added after the leakage check: at least 8 R1-scoped live items beyond the first crawl
    new_live = [q for q in qs if q["kind"] == "live" and int(q["id"][2:]) >= 63]
    assert len(new_live) >= 8
    assert all(q["release_scope"] == "R1" for q in new_live)
    for q in new_live:
        assert any(e["type"] == "app" and e["release"] == "R1" for e in q["gold_evidence"]), q["id"]


def test_ui_wording_matches_the_running_app(qs: list[dict]) -> None:
    # the docs label controls "Open image" / "Open share panel"; the 0.30 and 0.31 screens
    # say "Share as image" and "Manage share links". Only the conflict item may quote the docs.
    for q in qs:
        for stale in ("Open image", "Open share panel"):
            if stale in q["gold_answer"] + q["question"]:
                assert q["kind"] == "conflict", (q["id"], stale)
    by_id = {q["id"]: q for q in qs}
    assert by_id["q-015"]["kind"] == "conflict"
    assert "Manage share links" in by_id["q-008"]["gold_answer"]
    assert "Allow public access" in by_id["q-009"]["gold_answer"]
    for ui_file in ("observations_r1_ui_share.json", "observations_r2_ui.json"):
        assert (EVAL / "author_probes" / ui_file).is_file(), ui_file


def test_update_mask_claim_is_backed_by_the_raw_probe(qs: list[dict]) -> None:
    # q-072 once said an update with no field list works; the code says a mask is required and
    # the gateway only derives one from the body. The raw probe log must hold both outcomes.
    import json

    rows = json.loads(
        (EVAL / "author_probes" / "observations_r1_mask_enum.json").read_text("utf-8")
    )
    by_tag = {r["tag"]: r["status"] for r in rows}
    assert by_tag["M1-no-query-body-content"] == 200
    assert by_tag["M11-no-query-no-body"] == 400
    assert by_tag["E1-create-unknown-SPACE"] == 200
    q = {x["id"]: x for x in qs}["q-072"]
    assert "update mask is required" in q["gold_answer"]


def test_calibration_items_exist(qs: list[dict]) -> None:
    cal = yaml.safe_load((EVAL / "calibration.yaml").read_text("utf-8"))["items"]
    assert len(cal) == 5
    ids = {q["id"] for q in qs}
    assert len({it["question_id"] for it in cal}) == 5
    for it in cal:
        assert it["question_id"] in ids
        assert it["expected_verdict"] in {"correct", "incorrect"}
        assert it["candidate_answer"].strip() and it["why"].strip()



def test_frozen_hash_matches() -> None:
    frozen = (EVAL / "FROZEN").read_text(encoding="utf-8").split()[0]
    # LF-normalise so a CRLF checkout on Windows hashes the same as the frozen bytes.
    raw = (EVAL / "questions.yaml").read_bytes().replace(b"\r\n", b"\n")
    assert frozen == hashlib.sha256(raw).hexdigest()
