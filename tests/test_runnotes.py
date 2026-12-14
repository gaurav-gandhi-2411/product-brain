from __future__ import annotations

import json
from pathlib import Path

from brain import runnotes


def _run(out: Path, name: str, rows: list[dict], log: str | None) -> None:
    d = out / "eval" / name
    d.mkdir(parents=True)
    d.joinpath("answers.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    if log is not None:
        out.joinpath(f"{name}.log").write_text(log, encoding="utf-8")


def _rows(n: int, calls: int, cached: int) -> list[dict]:
    return [{"qid": f"q-{i}", "calls": calls, "cached_calls": cached, "status": "answer"}
            for i in range(n)]  # fmt: skip


def test_clean_run_is_comparable(tmp_path: Path) -> None:
    _run(tmp_path, "a", _rows(4, 4, 0), "answered 4 of 4\n")
    (note,) = runnotes.run_notes(tmp_path, ["a"])
    assert "none resumed" in note and "not comparable" not in note


def test_resumed_rows_use_largest_count(tmp_path: Path) -> None:
    log = "resuming: 2 of 4 already answered\nresuming: 3 of 4 already answered\n"
    _run(tmp_path, "b", _rows(4, 4, 0), log)
    (note,) = runnotes.run_notes(tmp_path, ["b"])
    assert "3 of 4 rows were resumed" in note and "not comparable" in note


def test_replay_detected_from_cached_calls(tmp_path: Path) -> None:
    _run(tmp_path, "c", _rows(4, 4, 4), "")
    (note,) = runnotes.run_notes(tmp_path, ["c"])
    assert "replay: 4 of 4" in note and "not comparable" in note


def test_missing_log_is_not_claimed_clean(tmp_path: Path) -> None:
    _run(tmp_path, "d", _rows(2, 3, 0), None)
    (note,) = runnotes.run_notes(tmp_path, ["d"])
    assert "no per-run log" in note and "not comparable" in note


def test_partly_cached_run_is_flagged(tmp_path: Path) -> None:
    rows = _rows(3, 4, 4) + _rows(7, 4, 0)
    for i, r in enumerate(rows):
        r["qid"] = f"q-{i}"
    _run(tmp_path, "f", rows, "")
    (note,) = runnotes.run_notes(tmp_path, ["f"])
    assert "3 of 10 rows had every call served" in note and "not comparable" in note


def test_run_without_resume_line_in_log_reports_zero(tmp_path: Path) -> None:
    _run(tmp_path, "e", _rows(2, 3, 1), "other output\n")
    assert runnotes.run_facts(tmp_path, "e")["resumed"] == 0
