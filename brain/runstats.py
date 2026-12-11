from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from brain import llm


def _pct(xs: list[float], p: float) -> float:
    s = sorted(xs)
    return round(s[min(len(s) - 1, round(p * (len(s) - 1)))], 2) if s else 0.0


def summarise(run_dir: Path, log_path: Path | None = None, model: str = "sonnet") -> dict[str, Any]:
    """Latency and cost numbers for one eval run, from its answers and the llm call log."""
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in (run_dir / "answers.jsonl").read_text("utf-8").splitlines()]
    ok = [r for r in rows if r.get("status") != "error"]
    log = [
        json.loads(x)
        for x in (log_path or llm.LOG_PATH).read_text("utf-8").splitlines()
        if x.strip()
    ]
    window = [
        c for c in log
        if meta["t_start"] <= c["ts"] <= meta["t_end"] + 5 and c.get("model") == model
    ]  # fmt: skip
    real = [c["wall_s"] for c in window if not c["cached"]]
    by_kind: dict[str, list[int]] = defaultdict(list)
    for r in ok:
        by_kind[r["kind"]].append(r["calls"])
    n = max(1, len(ok))
    return {
        "run": meta["run"], "questions_run": len(rows), "errors": len(rows) - len(ok),
        "llm_calls_in_window": len(window), "calls_not_cached": len(real),
        "cache_hit_rate": round(1 - len(real) / len(window), 3) if window else None,
        "call_wall_p50_s": _pct(real, 0.5), "call_wall_p95_s": _pct(real, 0.95),
        "calls_per_question_mean": round(sum(r["calls"] for r in ok) / n, 2),
        "calls_per_question_by_kind": {k: round(statistics.fmean(v), 2) for k, v in by_kind.items()},
        "tokens_in_per_question": round(sum(r["tokens_in"] for r in ok) / n),
        "tokens_out_per_question": round(sum(r["tokens_out"] for r in ok) / n),
        "question_wall_mean_s": round(sum(r["wall_s"] for r in ok) / n, 1),
        "run_wall_s": meta["wall_s"], "workers": meta["workers"],
        "wall_s_per_question_at_workers": round(meta["wall_s"] / max(1, len(rows)), 1),
    }  # fmt: skip
