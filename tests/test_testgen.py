from __future__ import annotations

from pathlib import Path
from typing import Any

from brain import testgen
from brain.pack import BUDGET_TEST_AUTHOR
from brain.retrieve import Hit


class FakeR:
    def graph(self, q: str, rels: list[str], limit: int = 12) -> list[Hit]:
        return [Hit("doc:R2:a", "R2", "fact", 0.9, f"share | f{n} | " + "z" * 600,
                    {"evidence": [{"source_id": f"doc:R2:a{n}"}]}) for n in range(30)]

    def text(self, q: str, rels: list[str], kinds: list[str] | None = None, limit: int = 8
             ) -> list[Hit]:  # fmt: skip
        return [Hit(f"ui:R2:{n}", "R2", "ui", 0.5, "u" * 900) for n in range(10)]


def test_context_budget_respected() -> None:
    p = testgen.build_context("share link", "R2", FakeR())  # type: ignore[arg-type]
    assert p.tokens <= BUDGET_TEST_AUTHOR
    assert p.kept and p.dropped


def test_extract_code_strips_fence() -> None:
    assert testgen.extract_code("```python\nx = 1\n```") == "x = 1\n"
    assert testgen.extract_code("x = 1") == "x = 1\n"


def test_trim_failure_keeps_tail_and_masks() -> None:
    out = "A" * 5000 + "TAIL"
    t = testgen.trim_failure(out)
    assert t.endswith("TAIL") and len(t) <= testgen.FAIL_CHARS + 5


def _ctx() -> Any:
    return testgen.build_context("share link", "R2", FakeR())  # type: ignore[arg-type]


def test_repair_loop_green_first_try(tmp_path: Path) -> None:
    calls: list[str] = []
    res = testgen.generate("f", "R2", _ctx(), lambda p, s: calls.append(p) or "a = 1",
                           lambda path: (True, "", 0.1), tmp_path)  # fmt: skip
    assert res["passed"] and len(res["attempts"]) == 1 and len(calls) == 1


def test_repair_loop_one_round_only(tmp_path: Path) -> None:
    prompts: list[str] = []
    runs: list[str] = []

    def llm_fn(p: str, s: str) -> str:
        prompts.append(p)
        return f"v = {len(prompts)}"

    def run(path: Path) -> tuple[bool, str, float]:
        runs.append(path.read_text(encoding="utf-8"))
        return False, "FAILURE-XYZ", 0.1

    res = testgen.generate("f", "R2", _ctx(), llm_fn, run, tmp_path)
    assert not res["passed"] and len(res["attempts"]) == 2
    assert len(prompts) == 2 and "FAILURE-XYZ" in prompts[1] and "v = 1" in prompts[1]
    assert runs == ["v = 1\n", "v = 2\n"]
    assert "GREEN" not in testgen.render_run_md("f", "R2", _ctx(), res, 1.0)


def test_repair_succeeds_second(tmp_path: Path) -> None:
    n = {"i": 0}

    def run(path: Path) -> tuple[bool, str, float]:
        n["i"] += 1
        return n["i"] == 2, "boom", 0.1

    res = testgen.generate("f", "R2", _ctx(), lambda p, s: "a = 1", run, tmp_path)
    assert res["passed"] and [a["passed"] for a in res["attempts"]] == [False, True]
