"""Per-run cost comparability notes, read from the run's own files.

A run's wall and token columns are only comparable when every row was answered cold in one go.
Two things break that, and both are detected from data instead of being asserted:

- resumed rows: the run log (out/<run>.log) holds `resuming: X of Y already answered` each time
  the run was restarted after a halt. X rows came from an earlier invocation (the largest X
  counts), so their wall and token numbers belong to another time window.
- replay: a row whose calls were all served from the disk cache (answers.jsonl `cached_calls`
  equal to `calls`, calls > 0) cost nothing and took no model time. When at least REPLAY_SHARE of
  the rows are like that, the run is a replay of an earlier sample, not a new one.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REPLAY_SHARE = 0.9  # share of all-cached rows at which a run counts as a replay
_RESUME_RE = re.compile(r"resuming: (\d+) of (\d+) already answered")


def run_facts(out_dir: Path, name: str) -> dict[str, Any]:
    """Resumed row count (None when there is no per-run log) and all-cached row share."""
    ans = out_dir / "eval" / name / "answers.jsonl"
    rows: dict[str, dict[str, Any]] = {}
    if ans.exists():
        for line in ans.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("repeat", 0) == 0 and r.get("status") != "error":
                    rows[r["qid"]] = r
    cached = sum(1 for r in rows.values() if r.get("calls", 0) > 0
                 and r.get("cached_calls", 0) >= r.get("calls", 0))  # fmt: skip
    log = out_dir / f"{name}.log"
    resumed: int | None = None
    if log.exists():
        found = [
            int(m.group(1))
            for m in _RESUME_RE.finditer(log.read_text(encoding="utf-8", errors="replace"))
        ]
        resumed = max(found) if found else 0
    return {"n": len(rows), "resumed": resumed, "all_cached": cached,
            "cached_share": cached / len(rows) if rows else 0.0}  # fmt: skip


def run_note(name: str, facts: dict[str, Any]) -> str:
    """One sentence on whether this run's wall and token numbers are comparable."""
    n = facts["n"]
    parts: list[str] = []
    comparable = True
    if n and facts["cached_share"] >= REPLAY_SHARE:
        parts.append(f"replay: {facts['all_cached']} of {n} rows had every call served from "
                     "the cache, so wall and tokens are replay values")  # fmt: skip
        comparable = False
    elif facts["all_cached"] > 0:
        parts.append(f"{facts['all_cached']} of {n} rows had every call served from the cache "
                     "(their wall time is a cache read)")  # fmt: skip
        comparable = False
    if facts["resumed"] is None:
        parts.append("no per-run log, resumed rows not known")
        comparable = False
    elif facts["resumed"] > 0:
        parts.append(f"{facts['resumed']} of {n} rows were resumed from an earlier invocation")
        comparable = False
    if comparable:
        parts.append(f"all {n} rows answered in one invocation, none resumed, "
                     f"{facts['all_cached']} fully cached")  # fmt: skip
    return (
        f"{name}: "
        + "; ".join(parts)
        + ("." if comparable else "; wall and token numbers are not comparable.")
    )


def run_notes(out_dir: Path, names: list[str]) -> list[str]:
    """One line per run name, from the files under out_dir."""
    return [run_note(n, run_facts(out_dir, n)) for n in names]
