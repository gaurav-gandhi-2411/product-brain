from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parent.parent / "eval"
LABELS = {"duplicate", "regression", "expected", "fix_not_regression"}
TOPICS = {"visibility", "share", "access_mode", "attachments", "rss", "spaces", "other"}
RES_TYPES = {"duplicate", "pr", "maintainer_statement"}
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
}
# Same shapes brain.redact masks; a hit means a raw token slipped through.
RAW_TOKEN = re.compile(r"(?i)(share_token=(?!<)[^&\s\"'<>]+|shares/(?!<)[A-Za-z0-9_-]{4,})")


@pytest.fixture(scope="module")
def bugs() -> list[dict]:
    return json.loads((EVAL / "bugs.json").read_text(encoding="utf-8"))


def test_at_least_twelve_and_unique(bugs: list[dict]) -> None:
    assert len(bugs) >= 12
    assert len({b["id"] for b in bugs}) == len(bugs)
    assert len({b["issue_number"] for b in bugs}) == len(bugs)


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
        if label in {"regression", "fix_not_regression"}:
            assert res["type"] in {"pr", "maintainer_statement"}, b["id"]
            assert res["fix_pr"] or res.get("fix_commit"), b["id"]
        if label == "regression":
            assert res["fix_pr"] and res["shipped_in"], b["id"]


def test_no_raw_tokens(bugs: list[dict]) -> None:
    text = json.dumps(bugs)
    assert not RAW_TOKEN.search(text)


def test_frozen_hash_matches() -> None:
    frozen = (EVAL / "FROZEN_BUGS").read_text(encoding="utf-8").split()[0]
    # Normalise line endings so a CRLF checkout on Windows hashes the same as the frozen LF bytes.
    raw = (EVAL / "bugs.json").read_bytes().replace(b"\r\n", b"\n")
    assert frozen == hashlib.sha256(raw).hexdigest()
