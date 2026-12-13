from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from brain import triage
from brain.pack import BUDGET_TRIAGE_PER_REPORT
from brain.retrieve import Hit

BUG: dict[str, Any] = {
    "id": "bug-xx", "issue_number": 77, "url": "https://github.com/usememos/memos/issues/77",
    "title": "Share link broken", "created_at": "2026-10-01", "closed_at": "2026-10-05",
    "reported_against": "v0.31.0", "pre_R1": False, "reference_label": "regression",
    "resolution": {"quote": "SECRETRESOLUTION by design"}, "slice_topic": "share",
    "label_confidence": "high", "repro": {"r1": "works", "r2": "fails"},
    "body": "### Pre-submission Checklist\n\n- [x] boilerplate\n\n### Current Behavior\n\n"
            "share link gives 404\n\n### Regression Information\n\nworked in 0.30\n",
}


class FakeR:
    def graph(self, q: str, rels: list[str], limit: int = 12) -> list[Hit]:
        if rels == ["R2"]:
            return [Hit("doc:R2:a", "R2", "fact", 0.9, "share | url | /memos/{id}/shares",
                        {"valid_from": "R1", "valid_to": None, "status": "current",
                         "evidence": [{"source_id": "doc:R2:a"}]}),
                    Hit("issue:#77", "R2", "fact", 0.9, "self | echo | x",
                        {"valid_from": "R2", "evidence": [{"source_id": "issue:#77"}]})]
        return [Hit("doc:R1:b", "R1", "fact", 0.9, "share | scheme | old",
                    {"valid_from": "R1", "valid_to": "R1", "status": "retired",
                     "evidence": [{"source_id": "doc:R1:b"}]})]

    def text(self, q: str, rels: list[str], kinds: list[str] | None = None, limit: int = 8
             ) -> list[Hit]:  # fmt: skip
        if kinds == ["issue", "pr"]:
            return [Hit("issue:#77", "R2", "issue", 0.5, "self"),
                    Hit("issue:#5", "R1", "issue", 0.5, "x" * 20000)]
        return [Hit("doc:R2:c", "R2", "doc", 0.7, "y" * 20000)]


def test_prompt_has_no_label_or_resolution() -> None:
    p = triage.build_context(BUG, FakeR())  # type: ignore[arg-type]
    prompt = triage.make_prompt(BUG, p)
    assert "SECRETRESOLUTION" not in prompt
    assert "reference_label" not in prompt
    assert "boilerplate" not in prompt
    assert "worked in 0.30" in prompt
    assert set(triage.prompt_view(BUG)) == set(triage.PROMPT_FIELDS)


def test_packer_budget_and_self_issue_excluded() -> None:
    p = triage.build_context(BUG, FakeR())  # type: ignore[arg-type]
    assert p.tokens <= BUDGET_TRIAGE_PER_REPORT
    assert "issue:#77" not in p.text and "echo" not in p.text
    assert "FACT valid R1..R1" in p.text and "FACT valid R1..now" in p.text
    assert "issue:#5" in p.text


def test_parse_verdict_validates() -> None:
    ids = {"issue:#5", "doc:R2:a"}
    v = triage.parse_verdict(
        '{"label": "Duplicate", "reason": "same\\nroot", "evidence_ids": ["issue:#5", "bogus"],'
        ' "confidence": "high"}', ids)
    assert v == {"label": "duplicate", "reason": "same root", "evidence_ids": ["issue:#5"],
                 "confidence": "high"}
    bad = triage.parse_verdict("not json", ids)
    assert bad["label"] is None and bad["evidence_ids"] == []
    assert triage.parse_verdict('{"label": "wontfix"}', ids)["label"] is None


def test_link_for() -> None:
    assert triage.link_for("issue:#5").endswith("/issues/5")
    assert triage.link_for("pr:#9").endswith("/pull/9")
    assert triage.link_for("doc:R2:a") == "doc:R2:a"


def test_metrics_counts() -> None:
    rows = [
        {"predicted": "regression", "reference": "regression"},
        {"predicted": "regression", "reference": "bug_not_regression"},
        {"predicted": "bug_not_regression", "reference": "bug_not_regression"},
        {"predicted": "unparsed", "reference": "bug_not_regression"},
    ]
    m = triage.metrics(rows)
    assert m["correct"] == 2 and m["majority_correct"] == 3
    assert m["per_label"]["regression"]["precision"] == 0.5
    assert m["per_label"]["bug_not_regression"]["recall"] == round(1 / 3, 3)
    assert m["per_label"]["duplicate"]["recall"] is None


def test_run_triage_end_to_end_fake(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(triage, "Retriever", lambda *a, **k: _Closable())
    bugs = tmp_path / "bugs.json"
    bugs.write_text(json.dumps([BUG]), encoding="utf-8")
    seen: list[str] = []

    def fake(prompt: str, system: str) -> str:
        seen.append(prompt)
        return '{"label": "regression", "reason": "r", "evidence_ids": [], "confidence": "low"}'

    res = triage.run_triage(bugs, llm_fn=fake, out_dir=tmp_path)
    assert res["metrics"]["accuracy"] == 1.0
    assert "SECRETRESOLUTION" not in seen[0]
    assert (tmp_path / "triage_report.md").read_text(encoding="utf-8").count("| yes |") == 1
    assert json.loads((tmp_path / "triage_report.json").read_text())["metrics"]["n"] == 1


class _Closable(FakeR):
    def close(self) -> None:
        pass
