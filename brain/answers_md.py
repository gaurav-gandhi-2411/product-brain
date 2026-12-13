from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from brain.judge import collapse
from brain.redact import mask

REPO = "https://github.com/usememos/memos"
RELEASE_NAME = {"R1": "Memos 0.30.0", "R2": "Memos 0.31.0"}
MAX_WORDS = 120
MAX_SOURCES = 8

STATUS_WORDS = {
    "answer": "answered",
    "answer_with_conflict": "answered, and notes that the sources conflict",
    "unknown": "says it does not know",
    "ask_human": "asks a human to decide",
}
YES_NO = {"correct": "yes", "partial": "partly", "wrong": "no"}
_SENT = re.compile(r"(?<=[.!?])\s+")


def trim_words(text: str, limit: int = MAX_WORDS) -> str:
    """Keep whole sentences up to about `limit` words; cut a single long one with an ellipsis."""
    text = " ".join(text.split())
    if len(text.split()) <= limit:
        return text
    out: list[str] = []
    n = 0
    for s in _SENT.split(text):
        w = len(s.split())
        if n + w > limit:
            break
        out.append(s)
        n += w
    if out:
        return " ".join(out)
    return " ".join(text.split()[:limit]) + " ..."


def _human(s: str) -> str:
    s = re.sub(r"[-_]+", " ", s).strip()
    return s[:1].upper() + s[1:] if s else s


def _pretty_sym(sym: str) -> str:
    return sym.split(".")[-1] if sym else ""


def readable_source(i: str) -> tuple[str, str | None, str]:
    """(readable name, link or None, id for the small trailing parentheses)."""
    head, _, rest = i.partition(":")
    if head in ("issue", "pr"):
        num = rest.split("#")[-1]
        kind = "issues" if head == "issue" else "pull"
        word = "Issue" if head == "issue" else "Pull request"
        return f"{word} #{num}", f"{REPO}/{kind}/{num}", i
    if head == "doc":
        m = re.match(r"R\d:(?P<path>[^#]+)(?:#(?P<slug>.*))?$", rest)
        if m:
            page = _human(Path(m["path"]).stem)
            sec = f", section {_human(m['slug'])}" if m["slug"] else ""
            return f"Docs page: {page}{sec}", None, i
    if head in ("code", "test"):
        m = re.match(r"R\d:(?P<path>[^@#]+)(?:@[0-9a-f]+)?(?:#(?P<sym>.*))?$", rest)
        if m:
            what = "Code" if head == "code" else "Test"
            sym = f", {_pretty_sym(m['sym'])}" if m["sym"] else ""
            return f"{what}: {Path(m['path']).name}{sym}", None, i
    if head == "ui":
        parts = rest.split(":")
        if len(parts) >= 4:
            mode = {"pub": "public-mode", "priv": "private-mode"}.get(parts[1], parts[1])
            return f"App screen ({mode} instance, as {parts[2]}): {_human(parts[3])}", None, i
        return "App screen", None, i
    if head == "live":
        return "Live check on the running app", None, i
    if head == "probe":
        return "Feature presence probe", None, i
    return "Source", None, i


def source_lines(ids: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for i in ids:
        name, link, raw = readable_source(i)
        label = f"[{name}]({link})" if link else name
        seen.setdefault(label, raw)
    items = list(seen.items())
    out = [f"- {lab} ({mask(raw)})" for lab, raw in items[:MAX_SOURCES]]
    if len(items) > MAX_SOURCES:
        out.append(f"- and {len(items) - MAX_SOURCES} more")
    return out


def answer_prose(row: dict[str, Any]) -> str:
    parts = [str(row.get("answer_line") or "").strip()]
    if row.get("status") == "ask_human" and row.get("ab_question"):
        parts.append("The question for a human: " + str(row["ab_question"]).strip())
    if row.get("status") == "unknown" and row.get("missing"):
        parts.append("What I could not find: " + "; ".join(str(m) for m in row["missing"][:2]))
    if row.get("conflict_note"):
        parts.append("Conflict: " + str(row["conflict_note"]).strip())
    return mask(trim_words(" ".join(p for p in parts if p)))


def status_words(row: dict[str, Any]) -> str:
    if row.get("status") == "answer" and row.get("behaviour") == "answer_with_conflict":
        return STATUS_WORDS["answer_with_conflict"]
    return STATUS_WORDS.get(str(row.get("status")), str(row.get("status")))


def match_line(item: Any) -> str:
    c = item.consensus
    if c in YES_NO:
        return f"Matches expected? {YES_NO[c]} (judge consensus)"
    if c == "disputed":
        said = {}
        for name, shown in (("haiku", "haiku"), ("qwen", "local model")):
            v = item.verdicts.get(name)
            said[shown] = YES_NO.get((collapse(v[0]) or ""), "?") if v else "?"
        both = ", ".join(f"{k}: {v}" for k, v in said.items())
        return f"Matches expected? disputed, the judges split ({both}) (judge consensus)"
    return "Matches expected? not judged (judge consensus)"


def render_page(
    release: str, run: Any, items: dict[str, Any], qmap: dict[str, dict[str, Any]]
) -> str:
    name = RELEASE_NAME[release]
    head = [
        f"# What the brain answered about {name}",
        "",
        (
            f"These are the answers from the full configuration ({run.label}) for the questions "
            f"scoped to {name}. I did not edit the answers. The last line of each section is a "
            "grade from two language-model judges, not ground truth. "
            "Answers are trimmed to about 120 words."
        ),
        "",
    ]
    if not run.usable:
        return "\n".join([*head, f"Not run: {run.reason}.", ""])
    out = head
    for qid in sorted(run.rows):
        row = run.rows[qid]
        out += [
            f"## {qmap[qid]['question']} ({qid})",
            "",
            answer_prose(row),
            "",
            f"Status: {status_words(row)}.",
            "",
        ]
        src = source_lines(row.get("evidence_ids", []))
        out += ["Sources:", *src] if src else ["Sources: none cited."]
        out += ["", match_line(items[qid]), ""]
    missing = [q for q in run.expected if q not in run.rows]
    if missing:
        out += [f"Not answered in this run ({len(missing)}): " + ", ".join(missing), ""]
    return "\n".join(out)


def write_all(
    out_dir: Path, runs: dict[str, Any], items: dict[str, dict[str, Any]],
    qmap: dict[str, dict[str, Any]],
) -> None:  # fmt: skip
    for release, label in (("R1", "full@R1"), ("R2", "full@R2")):
        text = render_page(release, runs[label], items[label], qmap)
        (out_dir / f"answers_{release}.md").write_text(text, encoding="utf-8")
