from __future__ import annotations

import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from brain import db
from brain.agent import LLMFn, LLMOut, default_llm, parse_json
from brain.pack import BUDGET_TRIAGE_PER_REPORT, Item, Packed, est_tokens, pack
from brain.redact import mask
from brain.retrieve import Hit, Retriever

LABELS = ("duplicate", "regression", "expected", "bug_not_regression")
RELEASE = "R2"
REPO_URL = "https://github.com/usememos/memos"
OUT = db.ROOT / "out"
# Only these bug-record fields reach the prompt. Everything else (reference_label, resolution,
# repro, label_confidence, slice_topic, closed_at, pre_R1, fix and ship info) can carry the label.
PROMPT_FIELDS = ("title", "body", "created_at", "reported_against")
# issue template sections that hold the report itself, the rest is checklist boilerplate
SECTIONS = (
    "Affected Area", "Memos Version Tested", "Previous Version", "Environment Details",
    "Steps to Reproduce", "Current Behavior", "Expected Behavior", "Regression Information",
)  # fmt: skip
REPORT_CHARS = 1800

SYSTEM = "You are a QA lead triaging one bug report against a knowledge base. Reply with JSON only."

RUBRIC = """Label the report with exactly one of:
- duplicate: same root cause as an existing issue listed in the context (cite that issue id).
- regression: it worked at R1 (Memos 0.30.0) and is broken at R2 (0.31.0). Evidence: a fact that
  holds at R1 and is retired or changed at R2, or a report saying the previous release worked.
- expected: the behaviour matches documented or intended design (a doc, a fact, a documented
  breaking change); the reporter's expectation is what is off.
- bug_not_regression: a real bug that already existed at R1 too (or in a feature that is new at
  R2 and was never working). Use this when nothing shows R1 behaved correctly.
Facts show their validity as "valid R1..now" (still true), "valid R1..R1" (retired after R1) or
"valid R2..now" (new at R2). A real defect with no sign that R1 worked is bug_not_regression."""

SCHEMA = (
    '{"label": "duplicate|regression|expected|bug_not_regression", '
    '"reason": "one line", "evidence_ids": ["ids copied from the context brackets"], '
    '"confidence": "low|medium|high"}'
)


def prompt_view(bug: dict[str, Any]) -> dict[str, str]:
    """The only bug fields the model may see, masked."""
    return {k: mask(str(bug.get(k) or "")) for k in PROMPT_FIELDS}


def report_text(bug: dict[str, Any]) -> str:
    """Title plus the report sections of the body, template checklist dropped, clipped."""
    v = prompt_view(bug)
    body = v["body"]
    parts: list[str] = []
    for m in re.finditer(r"^### (.+?)\n(.*?)(?=^### |\Z)", body, re.DOTALL | re.MULTILINE):
        name, text = m.group(1).strip(), m.group(2).strip()
        if name in SECTIONS and text and text != "_No response_":
            parts.append(f"{name}: {text}")
    text = "\n".join(parts) if parts else body
    head = f"Title: {v['title']}\nReported against: {v['reported_against'] or 'unknown'}\n"
    return (head + text)[:REPORT_CHARS]


def link_for(sid: str) -> str:
    """Issue and pr ids become GitHub urls, any other brain id stays as it is."""
    m = re.fullmatch(r"(issue|pr):#(\d+)", sid)
    if not m:
        return sid
    return f"{REPO_URL}/{'issues' if m.group(1) == 'issue' else 'pull'}/{m.group(2)}"


def _query(bug: dict[str, Any]) -> str:
    text = report_text(bug)
    cur = re.search(r"Current Behavior: (.*)", text)
    return f"{bug['title']} {cur.group(1) if cur else ''}"


def _fact_item(h: Hit) -> Item:
    vf, vt = h.meta.get("valid_from"), h.meta.get("valid_to")
    ids = [e["source_id"] for e in h.meta.get("evidence", [])][:2] or [h.source_id]
    txt = f"FACT valid {vf or '?'}..{vt or 'now'} {h.text} | {h.meta.get('status')}"
    return Item(txt, "fact", ids, h.confidence)


def build_context(bug: dict[str, Any], r: Retriever, budget: int = BUDGET_TRIAGE_PER_REPORT
                  ) -> Packed:  # fmt: skip
    """Brain context for one report: facts at R2, facts retired at R1, issue and pr candidates,
    then doc, ui and code rows at R2. All of it goes through the shared packer."""
    q = _query(bug)
    own = f"issue:#{bug['issue_number']}"
    items: list[Item] = []
    for h in r.graph(q, [RELEASE], limit=8):
        if h.kind == "fact":
            items.append(_fact_item(h))
    for h in r.graph(q, ["R1"], limit=12):
        if h.kind == "fact" and h.meta.get("valid_to") == "R1":
            items.append(_fact_item(h))
    for h in r.text(q, ["R1", RELEASE], kinds=["issue", "pr"], limit=6):
        if h.source_id == own:
            continue
        # duplicates need the candidate issue to survive the cut, so it outranks other evidence
        items.append(Item(f"{h.kind.upper()} ({h.release}) {h.text}", "evidence",
                          [h.source_id], 10.0 + h.confidence))  # fmt: skip
    for h in r.text(q, [RELEASE], kinds=["doc", "ui", "code", "test"], limit=3):
        items.append(Item(f"{h.kind.upper()} ({RELEASE}) {h.text}", "evidence",
                          [h.source_id], h.confidence))  # fmt: skip
    # the report's own issue is not a candidate duplicate and its facts would echo the report
    items = [it for it in items if own not in it.source_ids]
    return pack(items, budget, label=f"triage:{bug['id']}")


def make_prompt(bug: dict[str, Any], packed: Packed) -> str:
    return (
        f"{RUBRIC}\n\nBug report:\n{report_text(bug)}\n\n"
        f"Brain context (release {RELEASE}; ids in brackets):\n{packed.text}\n\n"
        f"Reply with JSON: {SCHEMA}\nevidence_ids must be copied from the brackets above."
    )


def parse_verdict(text: str, packed_ids: set[str]) -> dict[str, Any]:
    """Strict parse: unknown label -> label None. Evidence ids not in the context are dropped."""
    raw = parse_json(text) or {}
    label = str(raw.get("label", "")).strip().lower()
    ids = raw.get("evidence_ids")
    ev = [str(i) for i in ids if str(i) in packed_ids] if isinstance(ids, list) else []
    conf = str(raw.get("confidence", "")).strip().lower()
    return {
        "label": label if label in LABELS else None,
        "reason": " ".join(str(raw.get("reason", "")).split())[:300],
        "evidence_ids": ev,
        "confidence": conf if conf in ("low", "medium", "high") else "low",
    }


def packed_ids(p: Packed) -> set[str]:
    return {i for it in p.kept for i in it.source_ids}


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    per: dict[str, dict[str, Any]] = {}
    for lab in LABELS:
        tp = sum(1 for r in rows if r["predicted"] == lab and r["reference"] == lab)
        pred = sum(1 for r in rows if r["predicted"] == lab)
        ref = sum(1 for r in rows if r["reference"] == lab)
        per[lab] = {
            "tp": tp, "predicted": pred, "reference": ref,
            "precision": round(tp / pred, 3) if pred else None,
            "recall": round(tp / ref, 3) if ref else None,
        }  # fmt: skip
    right = sum(1 for r in rows if r["predicted"] == r["reference"])
    maj_label, maj_n = Counter(r["reference"] for r in rows).most_common(1)[0]
    return {
        "n": n, "correct": right, "accuracy": round(right / n, 3), "per_label": per,
        "majority_label": maj_label, "majority_correct": maj_n,
        "majority_baseline": round(maj_n / n, 3),
    }  # fmt: skip


def _cell(s: str) -> str:
    return mask(s).replace("|", "/").replace("\n", " ")


def render_report(rows: list[dict[str, Any]], m: dict[str, Any], run: dict[str, Any]) -> str:
    out = ["# Triage report (R2 context, brain only)", ""]
    out.append("| bug | predicted | reason | evidence | reference | match |")
    out.append("|---|---|---|---|---|---|")
    for r in rows:
        ev = "<br>".join(_cell(link_for(i)) for i in r["evidence_ids"]) or "none"
        mark = "yes" if r["predicted"] == r["reference"] else "no"
        title = f"[{r['id']} #{r['issue_number']} {_cell(r['title'])}]({r['url']})"
        out.append(f"| {title} | {r['predicted']} | {_cell(r['reason'])} | {ev} "
                   f"| {r['reference']} | {mark} |")  # fmt: skip
    out.append("")
    out.append(f"n = {m['n']}, which is tiny: one bug moves accuracy by {100 / m['n']:.1f} points "
               "and per-label numbers rest on 3 to 11 items.")
    out.append("")
    out.append("| label | reference n | predicted n | correct | precision | recall |")
    out.append("|---|---|---|---|---|---|")
    for lab, p in m["per_label"].items():
        pr = "n/a" if p["precision"] is None else f"{p['precision']:.2f}"
        rc = "n/a" if p["recall"] is None else f"{p['recall']:.2f}"
        out.append(f"| {lab} | {p['reference']} | {p['predicted']} | {p['tp']} | {pr} | {rc} |")
    out.append("")
    out.append(f"Accuracy {m['correct']}/{m['n']} = {m['accuracy']:.1%}. Majority baseline "
               f"(always `{m['majority_label']}`): {m['majority_correct']}/{m['n']} = "
               f"{m['majority_baseline']:.1%}.")
    out.append("")
    out.append(f"Run: {run['calls']} model calls ({run['cached']} cached), model {run['model']}, "
               f"{run['tokens_in']} input and {run['tokens_out']} output tokens, "
               f"{run['wall_s']:.0f} s wall. Context budget {BUDGET_TRIAGE_PER_REPORT} tokens per "
               f"report, largest used {run['max_context_tokens']}.")
    out.append("Prompt fields from the bug record: " + ", ".join(PROMPT_FIELDS) + ". The "
               "reference label and the maintainer resolution are never in the prompt.")
    return "\n".join(out) + "\n"


def run_triage(
    bugs_path: Path | None = None, db_path: str | Path | None = None,
    llm_fn: LLMFn | None = None, model: str = "sonnet", out_dir: Path | None = None,
    workers: int = 2,
) -> dict[str, Any]:  # fmt: skip
    bugs = json.loads((bugs_path or db.ROOT / "eval" / "bugs.json").read_text(encoding="utf-8"))
    fn = llm_fn or default_llm(model)
    out_dir = out_dir or OUT
    r = Retriever(db_path or db.DEFAULT_DB, memory=False)  # read-only connection
    ctxs = [build_context(b, r) for b in bugs]
    r.close()
    t0 = time.time()

    def one(i: int) -> dict[str, Any]:
        b, p = bugs[i], ctxs[i]
        prompt = make_prompt(b, p)
        res = fn(prompt, SYSTEM)
        o = res if isinstance(res, LLMOut) else LLMOut(res)
        v = parse_verdict(o.text, packed_ids(p))
        return {
            "id": b["id"], "issue_number": b["issue_number"], "url": b["url"],
            "title": b["title"], "predicted": v["label"] or "unparsed", "reason": v["reason"],
            "evidence_ids": v["evidence_ids"], "confidence": v["confidence"],
            "reference": b["reference_label"], "context_tokens": p.tokens,
            "prompt_tokens_est": est_tokens(prompt), "cached": o.cached,
            "tokens_in": o.tokens_in, "tokens_out": o.tokens_out,
        }  # fmt: skip

    with ThreadPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(one, range(len(bugs))))
    m = metrics(rows)
    run = {
        "model": model, "calls": len(rows), "cached": sum(1 for x in rows if x["cached"]),
        "tokens_in": sum(x["tokens_in"] for x in rows),
        "tokens_out": sum(x["tokens_out"] for x in rows),
        "wall_s": time.time() - t0, "max_context_tokens": max(x["context_tokens"] for x in rows),
    }  # fmt: skip
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "triage_report.md").write_text(render_report(rows, m, run), encoding="utf-8")
    (out_dir / "triage_report.json").write_text(
        mask(json.dumps({"metrics": m, "run": run, "rows": rows}, indent=1)), encoding="utf-8")
    return {"metrics": m, "run": run, "rows": rows}
