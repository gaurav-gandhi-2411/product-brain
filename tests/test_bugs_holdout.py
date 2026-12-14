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
BASES = {
    "maintainer_text",
    "fix_pr_text",
    "fix_pr_text+git_history",
    "reporter_report+fix_commit",
    "duplicate_link",
}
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
    "label_basis",
    "in_slice",
    "repro",
}
# Same shapes brain.redact masks; a hit means a raw token slipped through.
RAW_TOKEN = re.compile(r"(?i)(share_token=(?!<)[^&\s\"'<>]+|shares/(?!<)[A-Za-z0-9_-]{4,})")


@pytest.fixture(scope="module")
def bugs() -> list[dict]:
    return json.loads((EVAL / "bugs_holdout.json").read_text(encoding="utf-8"))


def test_counts_and_unique(bugs: list[dict]) -> None:
    assert 6 <= len(bugs) <= 8
    assert len({b["id"] for b in bugs}) == len(bugs)
    assert len({b["issue_number"] for b in bugs}) == len(bugs)
    mix = Counter(b["reference_label"] for b in bugs)
    assert mix["regression"] >= 2
    assert mix["expected"] >= 1
    assert any(b["in_slice"] for b in bugs)


def test_no_overlap_with_frozen_set_or_archive(bugs: list[dict]) -> None:
    ours = {b["issue_number"] for b in bugs}
    main = {b["issue_number"] for b in json.loads((EVAL / "bugs.json").read_text("utf-8"))}
    v1_path = EVAL / "archive" / "bugs_v1.json"
    v1 = {b["issue_number"] for b in json.loads(v1_path.read_text("utf-8"))}
    assert not ours & main
    assert not ours & v1


def test_schema(bugs: list[dict]) -> None:
    for b in bugs:
        assert REQUIRED <= b.keys(), b["id"]
        assert b["reference_label"] in LABELS, b["id"]
        assert b["slice_topic"] in TOPICS, b["id"]
        assert b["label_confidence"] in {"high", "medium", "low"}, b["id"]
        assert b["label_basis"] in BASES, b["id"]
        assert isinstance(b["in_slice"], bool) and isinstance(b["pre_R1"], bool)
        assert b["pre_R1"] is False and b["created_at"] >= "2026-07-26", b["id"]
        assert len(b["body"]) <= 1500
        res = b["resolution"]
        assert res["type"] in RES_TYPES, b["id"]
        assert {"evidence", "fix_pr", "shipped_in"} <= res.keys(), b["id"]
        assert b["closed_at"], b["id"]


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


def test_no_live_repro_claimed(bugs: list[dict]) -> None:
    # Nothing in this set was run on a container; a claimed repro would need observations.
    for b in bugs:
        assert b["repro"] == {"r1": "not_run", "r2": "not_run", "observation_ids": []}, b["id"]


def test_no_raw_tokens(bugs: list[dict]) -> None:
    assert not RAW_TOKEN.search(json.dumps(bugs))


def test_frozen_hash_matches() -> None:
    frozen = (EVAL / "FROZEN_BUGS_HOLDOUT").read_text(encoding="utf-8").split()[0]
    # Normalise line endings so a CRLF checkout on Windows hashes the same as the frozen LF bytes.
    raw = (EVAL / "bugs_holdout.json").read_bytes().replace(b"\r\n", b"\n")
    assert frozen == hashlib.sha256(raw).hexdigest()
