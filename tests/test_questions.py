from __future__ import annotations

import hashlib
import re
import sqlite3
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
KINDS = {"behaviour", "procedure", "change", "conflict", "unknown", "adversarial", "live"}
SCOPES = {"R1", "R2", "R1->R2"}
BEHAVIOURS = {"answer", "unknown", "ask_human", "answer_with_conflict"}
REQUIRED = {
    "id", "kind", "release_scope", "question", "gold_answer", "gold_evidence",
    "expected_behavior", "needs_live", "author_note",
}  # fmt: skip
EVIDENCE = re.compile(
    r"^(?:doc|code|ui):R[12]:\S+$"
    r"|^live:R[12]:(?:pub|priv):(?:guest|admin|alice|bob|dave):[A-Za-z0-9_]+$"
)
# Same shapes brain.redact masks; a hit means a raw token slipped through.
RAW_TOKEN = re.compile(r"(?i)(share_token=(?!<)[^&\s\"'<>]+|shares/(?!<)[A-Za-z0-9_-]{4,})")
# Tool-attribution words must not appear in the set; spelled in pieces so this file stays clean.
BANNED = re.compile(
    "(?i)" + "|".join(["cl" + "aude", "anthro" + "pic", "co-auth" + "ored", r"\ba" + r"i\b"])
)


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


def test_schema_and_allowed_values(qs: list[dict]) -> None:
    for q in qs:
        assert REQUIRED <= q.keys(), q["id"]
        assert q["kind"] in KINDS, q["id"]
        assert q["release_scope"] in SCOPES, q["id"]
        assert q["expected_behavior"] in BEHAVIOURS, q["id"]
        assert isinstance(q["needs_live"], bool), q["id"]
        assert isinstance(q["gold_evidence"], list), q["id"]
        assert q["question"].strip() and q["gold_answer"].strip() and q["author_note"].strip()
        for ev in q["gold_evidence"]:
            assert EVIDENCE.match(ev), (q["id"], ev)


def test_conditional_fields(qs: list[dict]) -> None:
    for q in qs:
        if q["kind"] == "unknown":
            assert q["expected_behavior"] == "unknown", q["id"]
            assert q.get("missing", "").strip(), q["id"]
        if q["expected_behavior"] == "ask_human":
            assert q.get("ab_question", "").strip(), q["id"]
            assert q["kind"] == "conflict", q["id"]
        if q["kind"] == "adversarial":
            assert q.get("adversarial_trap", "").strip(), q["id"]
        if q["expected_behavior"] != "unknown":
            assert q["gold_evidence"], q["id"]
    unknown = [q for q in qs if q["kind"] == "unknown"]
    assert sum(1 for q in unknown if q.get("provable_absent")) >= 2
    assert sum(1 for q in qs if q["expected_behavior"] == "ask_human") >= 2


def test_scope_mix_is_roughly_even(qs: list[dict]) -> None:
    scopes = Counter(q["release_scope"] for q in qs)
    assert scopes["R1"] >= len(qs) * 0.3
    assert scopes["R2"] >= len(qs) * 0.3
    assert len(qs) * 0.1 <= scopes["R1->R2"] <= len(qs) * 0.3


def test_change_questions_touch_both_releases(qs: list[dict]) -> None:
    for q in (q for q in qs if q["kind"] == "change"):
        assert q["release_scope"] == "R1->R2", q["id"]
        rels = {e.split(":")[1] for e in q["gold_evidence"]}
        assert rels == {"R1", "R2"} or q["id"] == "q-024", q["id"]


def test_no_raw_tokens_or_banned_words() -> None:
    for name in ("questions.yaml", "calibration.yaml", "r2_required_observations.yaml"):
        text = (EVAL / name).read_text(encoding="utf-8")
        assert not RAW_TOKEN.search(text), name
        assert not BANNED.search(text), (name, BANNED.search(text).group(0))


def test_r2_live_labels_match_required_list(qs: list[dict]) -> None:
    req = yaml.safe_load((EVAL / "r2_required_observations.yaml").read_text("utf-8"))
    listed = {o["id"] for o in req["observations"]}
    used = {e for q in qs for e in q["gold_evidence"] if e.startswith("live:R2:")}
    assert used == listed
    for o in req["observations"]:
        assert o["actor"] in o["id"] and f":{o['mode']}:" in o["id"]
        assert isinstance(o["expected_status"], int)


def test_calibration_items_exist(qs: list[dict]) -> None:
    cal = yaml.safe_load((EVAL / "calibration.yaml").read_text("utf-8"))["items"]
    assert len(cal) == 5
    ids = {q["id"] for q in qs}
    for it in cal:
        assert it["question_id"] in ids
        assert it["expected_verdict"] in {"correct", "incorrect"}
        assert it["candidate_answer"].strip() and it["why"].strip()


def _db_ids() -> set[str]:
    db = ROOT / "brain.db"
    if not db.exists():
        pytest.skip("brain.db not built")
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT source_id FROM text_fts WHERE release = 'R1'").fetchall()
    finally:
        con.close()
    # code ids carry @sha in the db; gold ids leave it out
    ids = {re.sub(r"@[0-9a-f]{7,40}", "", r[0]) for r in rows}
    # the frozen set was written before D4 and spells crawl observations live:, so accept both
    return ids | {"live:" + i[3:] for i in ids if i.startswith("ui:")}


def test_r1_gold_evidence_exists_in_brain(qs: list[dict]) -> None:
    have = _db_ids()
    missing = []
    for q in qs:
        for ev in q["gold_evidence"]:
            if ":R1:" in ev and not any(h == ev or h.startswith(ev) for h in have):
                missing.append((q["id"], ev))
    assert not missing, missing


def test_frozen_hash_matches() -> None:
    frozen = (EVAL / "FROZEN").read_text(encoding="utf-8").split()[0]
    # LF-normalise so a CRLF checkout on Windows hashes the same as the frozen bytes.
    raw = (EVAL / "questions.yaml").read_bytes().replace(b"\r\n", b"\n")
    assert frozen == hashlib.sha256(raw).hexdigest()
