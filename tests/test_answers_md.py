from __future__ import annotations

from pathlib import Path

from brain import answers_md as am
from brain import score


def test_trim_words_keeps_whole_sentences() -> None:
    text = " ".join(f"Sentence number {i} has a few words." for i in range(40))
    out = am.trim_words(text, 30)
    assert out.endswith(".") and len(out.split()) <= 30 and "..." not in out
    long_one = " ".join(["word"] * 300)
    assert am.trim_words(long_one, 50).endswith("...")
    assert am.trim_words("short answer.") == "short answer."


def test_readable_source_names_and_links() -> None:
    n, link, _ = am.readable_source("issue:#1006")
    assert n == "Issue #1006" and link == f"{am.REPO}/issues/1006"
    assert am.readable_source("pr:#12")[1] == f"{am.REPO}/pull/12"
    n, link, raw = am.readable_source("doc:R2:usage/sharing-memos.mdx#visibility-levels")
    assert n == "Docs page: Sharing memos, section Visibility levels" and link is None
    assert raw.startswith("doc:R2")
    n, _, _ = am.readable_source("code:R2:server/api/v1/x.go@d51c4d1#APIV1Service.check")
    assert n == "Code: x.go, check"
    n, _, _ = am.readable_source("ui:R2:pub:alice:spaces_list")
    assert n == "App screen (public-mode instance, as alice): Spaces list"


def test_source_lines_dedupe_and_cap() -> None:
    ids = ["issue:#1", "issue:#1"] + [f"issue:#{n}" for n in range(2, 14)]
    lines = am.source_lines(ids)
    assert len(lines) == am.MAX_SOURCES + 1 and lines[-1].startswith("- and ")
    assert sum("Issue #1]" in x for x in lines) == 1


def _run(usable: bool) -> score.RunData:
    r = score.RunData("full@R2", "m6_r2_full", "R2", ["q-1", "q-2"])
    if usable:
        r.status = "ok"
        r.rows = {
            "q-1": {"status": "unknown", "answer_line": "I don't know.", "missing": ["a thing"],
                    "evidence_ids": [], "behaviour": "unknown"},
            "q-2": {"status": "answer", "answer_line": "Yes it can.", "behaviour": "answer",
                    "evidence_ids": ["issue:#5"], "conflict_note": ""},
        }  # fmt: skip
    return r


def _item(qid: str, cons: str) -> score.Item:
    v = {"haiku": ("correct", ""), "qwen": ("wrong", "")}
    return score.Item("full@R2", qid, "k", "test", "R2", "answer", v, cons)


def test_render_page_sections_and_match_lines() -> None:
    qmap = {"q-1": {"question": "Does it count views?"}, "q-2": {"question": "Can it?"}}
    items = {"q-1": _item("q-1", "correct"), "q-2": _item("q-2", "disputed")}
    text = am.render_page("R2", _run(True), items, qmap)
    assert "## Does it count views? (q-1)" in text
    assert "Status: says it does not know." in text
    assert "Matches expected? yes (judge consensus)" in text
    assert "disputed, the judges split (haiku: yes, local model: no)" in text
    assert "[Issue #5](" in text


def test_render_page_for_a_run_that_did_not_happen(tmp_path: Path) -> None:
    r = _run(False)
    r.reason = "no run directory or answers file"
    text = am.render_page("R2", r, {}, {})
    assert "Not run: no run directory or answers file." in text
    am.write_all(tmp_path, {"full@R1": r, "full@R2": r}, {"full@R1": {}, "full@R2": {}}, {})
    assert (tmp_path / "answers_R1.md").exists() and (tmp_path / "answers_R2.md").exists()
