from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from brain.db import ROOT
from brain.redact import mask

# Hard budgets in estimated tokens. The test author and triager are used from M3.
BUDGET_ANSWER = 6000
BUDGET_TEST_AUTHOR = 3000
BUDGET_TRIAGE_PER_REPORT = 1500

LOG_PATH = ROOT / ".cache" / "pack_log.jsonl"
# current facts first, then procedures, then raw evidence snippets
RANK = {"fact": 0, "procedure": 1, "evidence": 2}
MIN_TRUNC_TOKENS = 40  # below this a truncated snippet carries no meaning, drop it instead
_lock = threading.Lock()


def est_tokens(text: str) -> int:
    """chars / 4, rounded up. Crude on purpose: the budget is a ceiling, not a bill."""
    return (len(text) + 3) // 4


@dataclass
class Item:
    text: str
    kind: str  # fact | procedure | evidence
    source_ids: list[str]
    score: float = 0.0  # tie-break inside a kind, higher first
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Packed:
    text: str
    kept: list[Item]
    dropped: list[dict[str, Any]]
    tokens: int
    budget: int


def _line(it: Item) -> str:
    ids = ",".join(it.source_ids)
    return f"[{ids}] {mask(it.text)}"


def pack(items: list[Item], budget_tokens: int, label: str = "") -> Packed:
    """Greedy fill by (kind rank, score). A snippet that nearly fits is truncated, others dropped."""
    order = sorted(enumerate(items), key=lambda p: (RANK.get(p[1].kind, 9), -p[1].score, p[0]))
    kept: list[Item] = []
    lines: list[str] = []
    dropped: list[dict[str, Any]] = []
    used = 0
    seen: set[str] = set()
    for _, it in order:
        line = _line(it)
        if line in seen:
            dropped.append(_drop(it, "duplicate"))
            continue
        cost = est_tokens(line) + 1  # newline
        if used + cost <= budget_tokens:
            seen.add(line)
            kept.append(it)
            lines.append(line)
            used += cost
            continue
        room = budget_tokens - used
        if it.kind == "evidence" and room >= MIN_TRUNC_TOKENS:
            seen.add(line)
            cut = line[: room * 4 - 8].rstrip() + " ..."
            kept.append(Item(cut.split("] ", 1)[-1], it.kind, it.source_ids, it.score, it.meta))
            lines.append(cut)
            used += est_tokens(cut) + 1
            dropped.append(_drop(it, "truncated_to_fit"))
            continue
        dropped.append(_drop(it, "over_budget"))
    packed = Packed("\n".join(lines), kept, dropped, used, budget_tokens)
    _log(label, packed, len(items))
    return packed


def _drop(it: Item, why: str) -> dict[str, Any]:
    return {"source_ids": it.source_ids, "kind": it.kind, "reason": why}


def _log(label: str, p: Packed, n_in: int) -> None:
    rec = {
        "ts": time.time(), "label": label, "items_in": n_in, "kept": len(p.kept),
        "dropped": len(p.dropped), "tokens": p.tokens, "budget": p.budget,
    }  # fmt: skip
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock, LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
