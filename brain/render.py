from __future__ import annotations

import re
from typing import TYPE_CHECKING

from brain.redact import mask

if TYPE_CHECKING:
    from brain.agent import Answer

QUOTE_CHARS = 140


def _one_line(s: str, n: int = QUOTE_CHARS) -> str:
    t = re.sub(r"\s+", " ", mask(s)).strip()
    return t if len(t) <= n else t[: n - 3].rstrip() + "..."


def render(a: Answer, cards: dict[str, dict[str, str]]) -> str:
    """Answer line, evidence lines, then confidence and release. Everything goes through mask."""
    out: list[str] = []
    if a.status == "unknown" and a.absent_probe_ids:
        rel = ", ".join(a.releases)
        out.append(f"I looked and it is not there in {rel}. {mask(a.answer_line)}".strip())
    elif a.status == "unknown":
        out.append(f"I don't know. {mask(a.answer_line)}".strip())
        if a.missing:
            out.append("Missing: " + "; ".join(_one_line(m, 120) for m in a.missing))
    elif a.status == "ask_human":
        out.append(f"I need a human to decide. {mask(a.answer_line)}".strip())
        out.append("Question: " + _one_line(a.ab_question, 400))
    else:
        out.append(mask(a.answer_line))
    if a.evidence_ids:
        out.append("Evidence:")
        for i in a.evidence_ids:
            c = cards.get(i, {})
            q = _one_line(c.get("quote", ""))
            out.append(
                f"- {c.get('type', '?')} | {_one_line(c.get('location', i), 90)} | "
                f'{c.get("release", "?")} | "{q}"  ({mask(i)})'
            )
    out.append(f"Confidence: {a.confidence:.2f} | Release: {', '.join(a.releases)}")
    if a.conflict_note:
        out.append("Conflict: " + _one_line(a.conflict_note, 400))
    return "\n".join(out)
