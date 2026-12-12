from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parent.parent / "eval"
LABELS = {"duplicate", "regression", "expected", "bug_not_regression"}
TOPICS = {"visibility", "share", "access_mode", "attachments", "rss", "spaces", "other"}
RES_TYPES = {"duplicate", "pr", "maintainer_statement"}
REPRO_STATES = {"works", "fails", "not_run"}
REQUIRED = {
    "id",
    "issue_number",
    "url",
    "title",
    "body",
    "created_at",
    "closed_at",
    "reported_against",
    "pre_R1",
    "reference_label",
    "resolution",
    "slice_topic",
    "label_confidence",
    "repro",
}
# Same shapes brain.redact masks; a hit means a raw token slipped through.
RAW_TOKEN = re.compile(r"(?i)(share_token=(?!<)[^&\s\"'<>]+|shares/(?!<)[A-Za-z0-9_-]{4,})")


@pytest.fixture(scope="module")
def bugs() -> list[dict]:
    return json.loads((EVAL / "bugs.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def observations() -> set[str]:
    rows = json.loads((EVAL / "bug_repro" / "observations.json").read_text(encoding="utf-8"))
    return {r["id"] for r in rows}


def test_counts_and_unique(bugs: list[dict]) -> None:
    assert len(bugs) >= 14
    assert len({b["id"] for b in bugs}) == len(bugs)
    assert len({b["issue_number"] for b in bugs}) == len(bugs)
    mix = Counter(b["reference_label"] for b in bugs)
    assert mix["regression"] >= 3
    assert mix["duplicate"] >= 2
    assert mix["expected"] >= 2


def test_schema(bugs: list[dict]) -> None:
    for b in bugs:
        assert REQUIRED <= b.keys(), b["id"]
        assert b["reference_label"] in LABELS, b["id"]
        assert b["slice_topic"] in TOPICS, b["id"]
        assert b["label_confidence"] in {"high", "medium", "low"}, b["id"]
        assert isinstance(b["pre_R1"], bool)
        assert len(b["body"]) <= 1500
        res = b["resolution"]
        assert res["type"] in RES_TYPES, b["id"]
        assert {"evidence", "fix_pr", "shipped_in"} <= res.keys(), b["id"]


def test_every_item_has_quoted_evidence(bugs: list[dict]) -> None:
    for b in bugs:
        ev = b["resolution"]["evidence"]
        assert ev, b["id"]
        for e in ev:
            assert e["quote"] and len(e["quote"]) <= 300, b["id"]
            assert e["kind"] and e["ref"] and e["url"].startswith("https://"), b["id"]


def test_label_resolution_consistency(bugs: list[dict]) -> None:
    for b in bugs:
        res, label = b["resolution"], b["reference_label"]
        if label == "duplicate":
            assert res["type"] == "duplicate" and res["duplicate_of"], b["id"]
        if label in {"regression", "bug_not_regression"}:
            assert res["type"] in {"pr", "maintainer_statement"}, b["id"]
            assert res["fix_pr"] or res.get("fix_commit"), b["id"]
        if label == "regression":
            assert res["shipped_in"], b["id"]


def test_bug_not_regression_has_reason(bugs: list[dict]) -> None:
    for b in bugs:
        if b["reference_label"] == "bug_not_regression":
            assert len(b.get("not_regression_reason", "")) > 20, b["id"]
        else:
            assert "not_regression_reason" not in b, b["id"]


def test_repro_fields_and_observations(bugs: list[dict], observations: set[str]) -> None:
    for b in bugs:
        rp = b["repro"]
        assert rp["r1"] in REPRO_STATES and rp["r2"] in REPRO_STATES, b["id"]
        assert set(rp["observation_ids"]) <= observations, b["id"]
        if rp["r1"] != "not_run" or rp["r2"] != "not_run":
            assert rp["observation_ids"], b["id"]


def test_every_regression_is_live_confirmed(bugs: list[dict]) -> None:
    for b in bugs:
        if b["reference_label"] != "regression":
            continue
        rp = b["repro"]
        assert rp["r1"] == "works", b["id"]
        if b.get("broken_in"):
            # later-release variant: R1 and R2 both work, the bug appears in a later tag
            assert rp["r2"] == "works" and b["broken_in"] != "v0.31.0", b["id"]
            assert any(o.endswith(b["broken_in"]) for o in rp["observation_ids"]), b["id"]
        else:
            assert rp["r2"] == "fails", b["id"]


def test_no_raw_tokens(bugs: list[dict], observations: set[str]) -> None:
    text = json.dumps(bugs) + (EVAL / "bug_repro" / "observations.json").read_text(encoding="utf-8")
    assert not RAW_TOKEN.search(text)


def test_frozen_hash_matches() -> None:
    frozen = (EVAL / "FROZEN_BUGS").read_text(encoding="utf-8").split()[0]
    # Normalise line endings so a CRLF checkout on Windows hashes the same as the frozen LF bytes.
    raw = (EVAL / "bugs.json").read_bytes().replace(b"\r\n", b"\n")
    assert frozen == hashlib.sha256(raw).hexdigest()
