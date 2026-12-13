from __future__ import annotations

import json
import re
import sqlite3
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from brain import db, triage
from brain.agent import ROLES, LLMFn, LLMOut, default_llm, parse_json
from brain.live import investigator as inv_mod
from brain.live.investigator import Investigation, persist
from brain.pack import BUDGET_TRIAGE_PER_REPORT, Item, Packed, pack
from brain.redact import mask
from brain.retrieve import _STOP, HINT_KINDS, Hit, Retriever, endpoint_hints

RELEASES = ("R1", "R2")
DOC_SHARE = 0.4  # of the context budget, kept for doc and design-doc evidence about the entity
LIVE_SHARE = 0.2  # of the budget, only claimed when this report has live facts
MAX_STEPS = 8
MIN_FACTS = 1  # fewer matching facts than this at R1 and at R2 means the brain cannot judge
MIN_OVERLAP = 2  # distinct report words a fact or row must share to count as matching
LIVE_BY = "live"
PRED_RESPONSE = "observed_response"
PRED_FINDING = "observed_finding"
DEFAULT_ROLE = "alice"
# words every report has, they say nothing about which behaviour is meant
_GENERIC_WORDS = (
    "regression memo issue error work working does doesn doesn't when after before still using version "
    "release expected behavior behaviour steps reproduce unable cannot fail broken wrong bug new "
    "open user instance page click button show shows shown which there their other should would "
    "could have been being only just also same each like need want make makes made get gets"
)
GENERIC = frozenset(_GENERIC_WORDS.split())

SYSTEM = triage.SYSTEM
GATE_SYSTEM = (
    "You decide whether a bug report can be reproduced on a disposable web app with an http "
    "client and a headless browser. Reply with JSON only."
)
GATE_RULES = """The app is Memos (a note-taking web app), started fresh with the users admin, alice,
bob and a guest who is not signed in, and no content. The tools are http calls to its REST api
and opening a page in a headless browser. Answer reproducible true only when the reported
behaviour can be seen that way in a few steps. Answer false when it needs a desktop or mobile
client, another database engine, an external service or the public internet, a special config or
deployment, an upgrade path, or a long-running or timing condition.
goal: one sentence naming what to do and what to look at, so a stranger could run it. Do not say
which release, do not say it is a regression, and do not say what the result should be.
role: the actor the goal is about, one of admin, alice, bob, guest."""
GATE_SCHEMA = '{"reproducible": true|false, "goal": "one sentence", "role": "alice"}'

RUBRIC = """Label the report with exactly one of:
- duplicate: same root cause as an existing issue listed in the context (cite that issue id).
- regression: it worked at R1 (Memos 0.30.0) and is broken at R2 (0.31.0). Evidence: a fact that
  holds at R1 and is retired or changed at R2, a LIVE fact seen at R1 only, or a report saying the
  previous release worked.
- expected: the behaviour matches documented or intended design. Read the DOC lines and the facts
  whose ids are doc sections or design docs first. If they say how it is meant to work, or name
  the change as intended (a breaking change, a setup step, a stated limit), and the reporter
  wants something else, the label is expected even when the report calls it a bug. Cite the doc.
- bug_not_regression: a real bug that already existed at R1 too (or in a feature that is new at
  R2 and was never working). Use this when nothing shows R1 behaved correctly and no doc says the
  behaviour is intended.
Facts show their validity as "valid R1..now" (still true), "valid R1..R1" (retired after R1) or
"valid R2..now" (new at R2). Facts tagged LIVE come from a fresh run of both releases for this
report: "valid R1..R1" was seen at R1 only, "valid R2..now" at R2 only, "valid R1..now" at both.
A real defect with no sign that R1 worked and no doc stating the intent is bug_not_regression."""


# ---- counters ------------------------------------------------------------------------------
@dataclass
class Counters:
    """What one bug cost. llm_calls includes the live investigator's own steps."""

    llm_calls: int = 0
    live_investigations: int = 0
    live_pairs: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cached: int = 0
    wall_s: float = 0.0

    def ask(self, fn: LLMFn, prompt: str, system: str) -> LLMOut:
        res = fn(prompt, system)
        o = res if isinstance(res, LLMOut) else LLMOut(res)
        self.llm_calls += 1
        self.cached += 1 if o.cached else 0
        self.tokens_in += o.tokens_in
        self.tokens_out += o.tokens_out
        return o

    def wrap_investigator_llm(self, base: inv_mod.LLMFn) -> inv_mod.LLMFn:
        """Counts the tokens of every step the investigator asks the model for."""

        def run(prompt: str, system: str) -> tuple[str, dict[str, Any]]:
            text, st = base(prompt, system)
            self.tokens_in += int(st.get("tokens_in", 0) or 0)
            self.tokens_out += int(st.get("tokens_out", 0) or 0)
            self.cached += 1 if st.get("cached") else 0
            return text, st

        return run

    def as_dict(self) -> dict[str, Any]:
        return {
            "llm_calls": self.llm_calls, "live_investigations": self.live_investigations,
            "live_pairs": self.live_pairs, "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out, "cached": self.cached, "wall_s": round(self.wall_s, 1),
        }  # fmt: skip


# ---- sufficiency: does the brain already say how R1 and R2 behave ---------------------------
def _stem(w: str) -> str:
    w = w.lower()
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def report_stems(bug: dict[str, Any]) -> set[str]:
    """Distinct content words of the report's title and current behaviour. Taken from the raw
    words, since retrieve.terms adds a second number form of each and would count a word twice."""
    out: set[str] = set()
    for w in re.findall(r"[A-Za-z0-9]+", triage._query(bug).lower()):
        s = _stem(w)
        if len(s) >= 3 and w not in _STOP and s not in GENERIC and not s.isdigit():
            out.add(s)
    return out


def _overlap(text: str, stems: set[str]) -> int:
    have = {_stem(w) for w in re.findall(r"[A-Za-z0-9]+", text)}
    return len(have & stems)


def _enough(text: str, stems: set[str]) -> bool:
    """A short report may have fewer than MIN_OVERLAP content words, then all of them must match."""
    return bool(stems) and _overlap(text, stems) >= min(MIN_OVERLAP, len(stems))


def matching_facts(bug: dict[str, Any], hits: list[Hit]) -> list[Hit]:
    """Facts about the reported behaviour. Facts that only say someone reported a problem, and
    anything from the report's own issue, are not behaviour and do not count."""
    stems, own = report_stems(bug), f"issue:#{bug['issue_number']}"
    seen: set[Any] = set()
    out: list[Hit] = []
    for h in hits:
        if h.kind != "fact" or h.meta.get("fact_id") in seen:
            continue
        parts = h.text.split(" | ")
        if len(parts) > 1 and parts[1] == "reported_issue":
            continue
        if own in [e["source_id"] for e in h.meta.get("evidence", [])]:
            continue
        if _enough(h.text, stems):
            seen.add(h.meta.get("fact_id"))
            out.append(h)
    return out


def sufficiency(bug: dict[str, Any], r: Retriever) -> dict[str, Any]:
    """Deterministic: count facts valid at R1 and at R2 that match the report, plus R1 ui and
    live observations that match. Insufficient means fewer than MIN_FACTS at both releases."""
    q = triage._query(bug)
    stems = report_stems(bug)
    n1 = len(matching_facts(bug, r.graph(q, ["R1"], limit=12)))
    obs = r.text(q, ["R1"], kinds=["ui", "live_observation"], limit=3)
    n1 += sum(1 for h in obs if _enough(h.text, stems))
    n2 = len(matching_facts(bug, r.graph(q, ["R2"], limit=12)))
    return {"r1": n1, "r2": n2, "insufficient": n1 < MIN_FACTS and n2 < MIN_FACTS,
            "stems": sorted(stems)}  # fmt: skip


# ---- gate -----------------------------------------------------------------------------------
def gate_prompt(bug: dict[str, Any]) -> str:
    """Title and report body only. The label fields never get here."""
    return (f"{GATE_RULES}\n\nBug report:\n{triage.report_text(bug)}\n\n"
            f"Reply with JSON: {GATE_SCHEMA}")  # fmt: skip


def parse_gate(text: str) -> dict[str, Any]:
    raw = parse_json(text) or {}
    goal = " ".join(str(raw.get("goal", "")).split())[:300]
    role = str(raw.get("role", "")).strip().lower()
    return {"reproducible": raw.get("reproducible") is True and bool(goal), "goal": goal,
            "role": role if role in ROLES else DEFAULT_ROLE}  # fmt: skip


# ---- context --------------------------------------------------------------------------------
def _doc_ids(h: Hit) -> list[str]:
    return [e["source_id"] for e in h.meta.get("evidence", []) if e["source_id"].startswith("doc:")]


def intent_items(bug: dict[str, Any], r: Retriever) -> list[Item]:
    """Facts backed by a doc section, and doc sections about the entity, at R2."""
    q = triage._query(bug)
    items: list[Item] = []
    for h in r.graph(q, [triage.RELEASE], limit=12):
        ids = _doc_ids(h) if h.kind == "fact" else []
        if ids:
            vf, vt = h.meta.get("valid_from"), h.meta.get("valid_to")
            items.append(Item(f"FACT valid {vf or '?'}..{vt or 'now'} {h.text} | doc",
                              "fact", ids[:2], h.confidence))  # fmt: skip
    for h in r.text(q, [triage.RELEASE], kinds=["doc"], limit=4):
        items.append(Item(f"DOC ({triage.RELEASE}) {h.text}", "evidence", [h.source_id],
                          h.confidence))  # fmt: skip
    return items


def run_id_for(bug: dict[str, Any]) -> str:
    return f"tri{bug['issue_number']}"


def live_items(con: sqlite3.Connection, run: str) -> list[Item]:
    """This report's own live facts, tagged LIVE. Facts of other reports never show up."""
    rows = con.execute(
        "SELECT f.id, f.subj, f.pred, f.obj, f.valid_from, f.valid_to FROM fact f WHERE "
        "f.created_by = ? AND EXISTS (SELECT 1 FROM fact_evidence e WHERE e.fact_id = f.id "
        "AND e.source_id LIKE ?) ORDER BY f.id",
        (LIVE_BY, f"live:%:{run}:%"),
    ).fetchall()
    items: list[Item] = []
    for fid, subj, pred, obj, vf, vt in rows:
        ev = [r[0] for r in con.execute(
            "SELECT source_id FROM fact_evidence WHERE fact_id = ? LIMIT 2", (fid,))]  # fmt: skip
        differs = vt == "R1" or vf == "R2"  # a difference between releases is the signal
        items.append(Item(f"LIVE FACT valid {vf}..{vt or 'now'} {subj} | {pred} | {obj}", "fact",
                          ev, 10.0 + (1.0 if differs else 0.0)))  # fmt: skip
    return items


def _core(text: str) -> str:
    """The claim without its validity prefix and status suffix, so one fact is packed once."""
    m = re.fullmatch(r"(?:LIVE )?FACT valid \S+ (.*?)(?: \| (?:current|retired|conflicted|doc))?",
                     text, re.DOTALL)  # fmt: skip
    return m.group(1) if m else text


def build_context2(
    bug: dict[str, Any], r: Retriever, live: list[Item] | None = None,
    budget: int = BUDGET_TRIAGE_PER_REPORT, doc_share: float = DOC_SHARE,
) -> Packed:  # fmt: skip
    """Live facts (when there are any), then a reserved doc and design-doc share, then the v1
    context (facts, issue and pr candidates, other rows) in what is left. Never over budget."""
    live = live or []
    parts: list[Packed] = []
    left = budget
    if live:
        p = pack(live, int(budget * LIVE_SHARE), label=f"triage2:live:{bug['id']}")
        parts.append(p)
        left -= p.tokens
    doc = pack(intent_items(bug, r), min(int(budget * doc_share), left),
               label=f"triage2:doc:{bug['id']}")  # fmt: skip
    parts.append(doc)
    left -= doc.tokens
    have = {_core(it.text) for p in parts for it in p.kept}
    base = triage.build_context(bug, r, budget=10**6)  # all items, ranked, nothing cut
    rest = [it for it in base.kept if _core(it.text) not in have]
    parts.append(pack(rest, left, label=f"triage2:rest:{bug['id']}"))
    kept = [it for p in parts for it in p.kept]
    text = "\n".join(p.text for p in parts if p.text)
    return Packed(text, kept, [d for p in parts for d in p.dropped],
                  sum(p.tokens for p in parts), budget)  # fmt: skip


def make_prompt(bug: dict[str, Any], packed: Packed) -> str:
    return (
        f"{RUBRIC}\n\nBug report:\n{triage.report_text(bug)}\n\n"
        f"Brain context (release {triage.RELEASE}; ids in brackets):\n{packed.text}\n\n"
        f"Reply with JSON: {triage.SCHEMA}\nevidence_ids must be copied from the brackets above."
    )


# ---- live facts -----------------------------------------------------------------------------
@dataclass
class LiveFact:
    subj: str
    pred: str
    obj: str
    valid_from: str
    valid_to: str | None
    evidence: list[tuple[str, str]]


def _clip(s: Any, n: int) -> str:
    t = re.sub(r"\s+", " ", mask(str(s))).strip()
    return t if len(t) <= n else t[: n - 3] + "..."


def _template(path: str) -> str:
    """Ids differ per run, so they become {id} and the same call matches across releases."""
    base, sep, q = str(path).partition("?")
    segs = ["{id}" if re.fullmatch(r"\d+", s) or (
        len(s) >= 6 and re.search(r"\d", s) and re.fullmatch(r"[A-Za-z0-9_-]+", s)
    ) else s for s in base.split("/")]  # fmt: skip
    return "/".join(segs) + sep + q


def _norm(text: str) -> str:
    t = re.sub(r"\d+", "<n>", text.lower().replace('"', "").replace("'", ""))
    return re.sub(r"\s+", " ", t).strip(" .")


def _release_facts(inv: Investigation, goal: str) -> dict[tuple[str, str, str], dict[str, Any]]:
    out: dict[tuple[str, str, str], dict[str, Any]] = {}
    ids = [o["id"] for o in inv.observations]
    for o in inv.observations:
        req = o["request"]
        what = (f"{req['method']} {_template(req['path'])}" if o["tool"] == "http"
                else f"open {_template(req['route'])}")  # fmt: skip
        subj, obj = f"{what} as {o['actor']}", f"status {o['status']}"
        span = _clip(o.get("body_excerpt") or o.get("dom_text") or "", 160)
        slot = out.setdefault((subj, PRED_RESPONSE, obj), {"obj": obj, "ev": []})
        slot["ev"].append((o["id"], span))
    for f in inv.findings:
        subj, text = f"live check: {_clip(goal, 100)}", _clip(f, 240)
        slot = out.setdefault((subj, PRED_FINDING, _norm(text)), {"obj": text, "ev": []})
        if not slot["ev"]:
            slot["ev"] = [(i, text[:160]) for i in ids[:4]]
    return out


def derive_live(invs: dict[str, Investigation], goal: str) -> list[LiveFact]:
    """Seen at R1 only: valid R1..R1. Seen at R2 only: valid from R2, open. Seen at both: valid
    from R1, open. A release whose run left no observation makes the comparison meaningless, so
    nothing is written then: an absent R2 run must not read as 'retired at R1'."""
    if not all(invs[r].observations for r in RELEASES):
        return []
    a, b = (_release_facts(invs[r], goal) for r in RELEASES)
    out: list[LiveFact] = []
    for k in [*a, *[k for k in b if k not in a]]:
        subj, pred, _ = k
        if k in a and k in b:
            ev = [*a[k]["ev"], *b[k]["ev"]]
            out.append(LiveFact(subj, pred, a[k]["obj"], "R1", None, ev))
        elif k in a:
            out.append(LiveFact(subj, pred, a[k]["obj"], "R1", "R1", a[k]["ev"]))
        else:
            out.append(LiveFact(subj, pred, b[k]["obj"], "R2", None, b[k]["ev"]))
    return out


def clear_run_facts(con: sqlite3.Connection, run: str) -> int:
    """Delete live facts a previous attempt wrote for this report, so a rerun does not stack."""
    ids = [r[0] for r in con.execute(
        "SELECT DISTINCT f.id FROM fact f JOIN fact_evidence e ON e.fact_id = f.id "
        "WHERE f.created_by = ? AND e.source_id LIKE ?", (LIVE_BY, f"live:%:{run}:%"))]  # fmt: skip
    for i in ids:
        con.execute("DELETE FROM fact_evidence WHERE fact_id = ?", (i,))
        con.execute("DELETE FROM conflict WHERE fact_a = ? OR fact_b = ?", (i, i))
        con.execute("DELETE FROM fact WHERE id = ?", (i,))
    return len(ids)


def write_live_facts(
    con: sqlite3.Connection, run: str, invs: dict[str, Investigation], goal: str
) -> list[int]:  # fmt: skip
    """Store both runs' observations as sources and the derived facts as normal fact rows with
    created_by 'live'. A fact retired at R1 carries R1 evidence only, which is what
    update.check_staleness requires of every retired fact."""
    for rel in RELEASES:
        persist(con, run, invs[rel])
    clear_run_facts(con, run)
    ids: list[int] = []
    for f in derive_live(invs, goal):
        cur = con.execute(
            "INSERT INTO fact(subj, pred, obj, confidence, valid_from, valid_to, status, "
            "created_by) VALUES (?,?,?,?,?,?,?,?)",
            (f.subj, f.pred, f.obj, inv_mod.CONFIDENCE, f.valid_from, f.valid_to,
             "retired" if f.valid_to else "current", LIVE_BY))  # fmt: skip
        fid = int(cur.lastrowid or 0)
        con.executemany("INSERT INTO fact_evidence(fact_id, source_id, span) VALUES (?,?,?)",
                        [(fid, s, sp) for s, sp in f.evidence])  # fmt: skip
        ids.append(fid)
    con.commit()
    return ids


# ---- one bug --------------------------------------------------------------------------------
InvestigateFn = Callable[..., Investigation]
RetrieverFactory = Callable[[str | Path, bool], Retriever]


def _retriever(path: str | Path, memory: bool) -> Retriever:
    return Retriever(path, memory=memory)


def live_pair(
    bug: dict[str, Any], gate: dict[str, Any], hints: list[str], c: Counters,
    investigate_fn: InvestigateFn, inv_llm: inv_mod.LLMFn | None,
) -> dict[str, Investigation]:  # fmt: skip
    """At most one pair per bug: R1 then R2, pub mode, MAX_STEPS each."""
    invs: dict[str, Investigation] = {}
    kw: dict[str, Any] = {"llm_fn": c.wrap_investigator_llm(inv_llm)} if inv_llm else {}
    for rel in RELEASES:
        inv = investigate_fn(gate["goal"], gate["role"], rel, "pub", hints, run_id_for(bug),
                             MAX_STEPS, **kw)  # fmt: skip
        c.live_investigations += 1
        c.llm_calls += int(inv.stats.get("llm_calls", 0))
        invs[rel] = inv
    c.live_pairs += 1
    return invs


def triage_bug(
    bug: dict[str, Any], db_path: str | Path, llm_fn: LLMFn, investigate_fn: InvestigateFn,
    inv_llm: inv_mod.LLMFn | None = None, retriever_factory: RetrieverFactory = _retriever,
    memory: bool = False,
) -> dict[str, Any]:  # fmt: skip
    """Sufficiency test, gate, live pair when both pass, then the label from brain facts only.
    db_path must be a scratch copy: live facts are written to it. memory=True lets the
    sufficiency test count facts earlier live runs wrote (the M5 re-triage); the first pass
    leaves it off so one report's live facts never decide another report's gate."""
    if Path(db_path).resolve() == db.DEFAULT_DB.resolve():
        raise ValueError("triage v2 writes live facts, give it a copy of brain.db, not brain.db")
    t0 = time.time()
    c = Counters()
    live: dict[str, Any] = {"insufficient": False, "gated": False, "reproducible": None,
                            "investigated": False, "facts": 0, "error": None}  # fmt: skip
    r = retriever_factory(db_path, False)
    if memory:
        from brain.retrieve import ensure_fact_fts

        ensure_fact_fts(db_path)  # the live facts are not in the search table until now
        rm = retriever_factory(db_path, True)
        suff = sufficiency(bug, rm)
        rm.close()
    else:
        suff = sufficiency(bug, r)
    live["insufficient"], live["r1_matches"], live["r2_matches"] = (
        suff["insufficient"], suff["r1"], suff["r2"])  # fmt: skip
    run = run_id_for(bug)
    if suff["insufficient"]:
        live["gated"] = True
        gate = parse_gate(c.ask(llm_fn, gate_prompt(bug), GATE_SYSTEM).text)
        live["reproducible"], live["goal"] = gate["reproducible"], gate["goal"]
        if gate["reproducible"]:
            hints = endpoint_hints(r.text(triage._query(bug), [triage.RELEASE],
                                          kinds=list(HINT_KINDS), limit=6))  # fmt: skip
            invs = live_pair(bug, gate, hints, c, investigate_fn, inv_llm)
            live["investigated"] = True
            live["error"] = next((i.error for i in invs.values() if i.error), None)
            con = db.connect(db_path)
            try:
                live["facts"] = len(write_live_facts(con, run, invs, gate["goal"]))
            finally:
                con.close()
    items: list[Item] = []
    if live["investigated"] or memory:
        con = db.connect(db_path)
        try:
            items = live_items(con, run)
        finally:
            con.close()
    p = build_context2(bug, r, items)
    r.close()
    prompt = make_prompt(bug, p)
    o = c.ask(llm_fn, prompt, SYSTEM)
    v = triage.parse_verdict(o.text, triage.packed_ids(p))
    c.wall_s = time.time() - t0
    return {
        "id": bug["id"], "issue_number": bug["issue_number"], "url": bug["url"],
        "title": bug["title"], "predicted": v["label"] or "unparsed", "reason": v["reason"],
        "evidence_ids": v["evidence_ids"], "confidence": v["confidence"],
        "reference": bug["reference_label"], "context_tokens": p.tokens,
        "live": live, "counters": c.as_dict(),
    }  # fmt: skip


# ---- run ------------------------------------------------------------------------------------
def scratch_db() -> Path:
    """%TEMP%\\claude\\product-brain\\<YYYYMMDD>\\triage_v2.db"""
    d = Path(tempfile.gettempdir()) / "claude" / "product-brain" / datetime.now().strftime("%Y%m%d")
    d.mkdir(parents=True, exist_ok=True)
    return d / "triage_v2.db"


def copy_db(src: str | Path, dst: Path) -> Path:
    """Consistent copy through the sqlite backup api. Refuses to write over the committed db."""
    if dst.resolve() == Path(src).resolve() or dst.resolve() == db.DEFAULT_DB.resolve():
        raise ValueError(f"refusing to copy onto {dst}")
    a = sqlite3.connect(f"file:{Path(src).as_posix()}?mode=ro", uri=True)
    b = sqlite3.connect(str(dst))
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    return dst


def render_report(rows: list[dict[str, Any]], m: dict[str, Any], run: dict[str, Any],
                  v1: dict[str, str]) -> str:  # fmt: skip
    base = triage.render_report(rows, m, {**run, "calls": run["llm_calls"]})
    out = [
        base.replace(
            "# Triage report (R2 context, brain only)",
            "# Triage report v2 (doc reserve, live reproduction)",
        ),
        "",
    ]
    out.append("| bug | reference | v1 | v2 | live | llm calls | investigations | tokens in/out "
               "| wall s |")  # fmt: skip
    out.append("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        lv, c = r["live"], r["counters"]
        state = ("pair" if lv["investigated"] else "not reproducible" if lv["gated"]
                 else "sufficient")  # fmt: skip
        out.append(f"| {r['id']} | {r['reference']} | {v1.get(r['id'], 'n/a')} | {r['predicted']} "
                   f"| {state} | {c['llm_calls']} | {c['live_investigations']} "
                   f"| {c['tokens_in']}/{c['tokens_out']} | {c['wall_s']} |")  # fmt: skip
    return "\n".join(out) + "\n"


NOTES = """What this is. v2 is a design change I made after seeing v1's results on these same 21
bugs, and I evaluate it on them too. There is no held-out set, so the v2 numbers are optimistic
and one bug moves accuracy by 4.8 points. I ran v2 once and changed nothing after seeing it. The
sufficiency test had three measurement defects (duplicated plural stems, three-letter words
dropped, `regression` counted as a content word); I fixed them after running the test read-only
over all 21 bugs, no threshold was tuned. bug-10 (pinned memos) and bug-18 (PDFs) have no intent
text anywhere in the brain, so no context change can reach them."""


def _links(ids: list[str]) -> str:
    return "<br>".join(triage._cell(triage.link_for(i)) for i in ids) or "none"


def render_combined(
    rows: list[dict[str, Any]], m: dict[str, Any], run: dict[str, Any],
    v1_rows: list[dict[str, Any]], m1: dict[str, Any], v1_run: dict[str, Any], v1_md: str,
) -> str:  # fmt: skip
    """v1 and v2 side by side, then the v1 report text exactly as it was."""
    one = {r["id"]: r for r in v1_rows}
    out = ["# Triage report: v1 and v2 on the same 21 bugs", "", NOTES.replace("\n", " "), ""]
    out += ["| | v1 | v2 |", "|---|---|---|"]
    out.append(f"| accuracy | {m1['correct']}/{m1['n']} = {m1['accuracy']:.1%} "
               f"| {m['correct']}/{m['n']} = {m['accuracy']:.1%} |")  # fmt: skip
    out.append(f"| majority baseline (always `{m['majority_label']}`) "
               f"| {m['majority_correct']}/{m['n']} = {m['majority_baseline']:.1%} "
               f"| {m['majority_correct']}/{m['n']} = {m['majority_baseline']:.1%} |")  # fmt: skip
    out.append("")
    out.append("| label | ref n | v1 predicted | v1 precision | v1 recall | v2 predicted "
               "| v2 precision | v2 recall |")  # fmt: skip
    out.append("|---|---|---|---|---|---|---|---|")

    def f(x: float | None) -> str:
        return "n/a" if x is None else f"{x:.2f}"

    for lab in triage.LABELS:
        a, b = m1["per_label"][lab], m["per_label"][lab]
        out.append(f"| {lab} | {b['reference']} | {a['predicted']} | {f(a['precision'])} "
                   f"| {f(a['recall'])} | {b['predicted']} | {f(b['precision'])} "
                   f"| {f(b['recall'])} |")  # fmt: skip
    out.append("")
    out.append(f"v2 run: {run['live_investigations']} live investigations in {run['live_pairs']} "
               f"pairs, {run['llm_calls']} model calls (gate, label and investigator steps; "
               f"{run['cached']} cached), {run['tokens_in']} input and {run['tokens_out']} output "
               f"tokens, {run['wall_s']:.0f} s wall, model {run['model']}.")  # fmt: skip
    out.append(f"v1 run: {v1_run['calls']} model calls ({v1_run['cached']} cached), "
               f"{v1_run['tokens_in']} input and {v1_run['tokens_out']} output tokens, "
               f"{v1_run['wall_s']:.0f} s wall.")  # fmt: skip
    out.append("")
    out.append("| bug | reference | v1 | v1 match | v2 | v2 match | live used | v2 reason "
               "| v2 evidence |")  # fmt: skip
    out.append("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        v1p = one.get(r["id"], {}).get("predicted", "n/a")
        t = f"[{r['id']} #{r['issue_number']}]({r['url']})"
        out.append(f"| {t} | {r['reference']} | {v1p} | {'yes' if v1p == r['reference'] else 'no'} "
                   f"| {r['predicted']} | {'yes' if r['predicted'] == r['reference'] else 'no'} "
                   f"| {'yes' if r['live']['investigated'] else 'no'} "
                   f"| {triage._cell(r['reason'])} | {_links(r['evidence_ids'])} |")  # fmt: skip
    return "\n".join(out) + "\n\n---\n\n" + v1_md


def write_combined(out_dir: Path, rows: list[dict[str, Any]], m: dict[str, Any],
                   run: dict[str, Any]) -> bool:  # fmt: skip
    """out/triage_report.md becomes the side by side report. The v1 text is kept in
    out/triage_report_v1.md and out/triage_report.json stays v1's."""
    p1, md = out_dir / "triage_report.json", out_dir / "triage_report.md"
    keep = out_dir / "triage_report_v1.md"
    if not p1.exists() or not md.exists():
        return False
    if not keep.exists():
        keep.write_text(md.read_text(encoding="utf-8"), encoding="utf-8")
    v1 = json.loads(p1.read_text(encoding="utf-8"))
    md.write_text(render_combined(rows, m, run, v1["rows"], v1["metrics"], v1["run"],
                                  keep.read_text(encoding="utf-8")), encoding="utf-8")  # fmt: skip
    return True


def run_triage2(
    bugs_path: Path | None = None, src_db: str | Path | None = None,
    work_db: Path | None = None, llm_fn: LLMFn | None = None, model: str = "sonnet",
    out_dir: Path | None = None, investigate_fn: InvestigateFn | None = None,
    inv_llm: inv_mod.LLMFn | None = None, only: list[str] | None = None,
    retriever_factory: RetrieverFactory = _retriever,
) -> dict[str, Any]:  # fmt: skip
    """All bugs one after another (live runs share docker). Reports go to out/triage2_report.*;
    the v1 report stays as it is."""
    bugs = json.loads((bugs_path or db.ROOT / "eval" / "bugs.json").read_text(encoding="utf-8"))
    if only:
        bugs = [b for b in bugs if b["id"] in only]
    fn = llm_fn or default_llm(model)
    inv_fn = investigate_fn or inv_mod.investigate
    il = inv_llm if inv_llm is not None else (inv_mod.default_llm() if investigate_fn is None
                                              else None)  # fmt: skip
    work = copy_db(src_db or db.DEFAULT_DB, work_db or scratch_db())
    out_dir = out_dir or triage.OUT
    t0 = time.time()
    rows = [triage_bug(b, work, fn, inv_fn, il, retriever_factory) for b in bugs]
    m = triage.metrics(rows)
    tot = {
        k: sum(r["counters"][k] for r in rows)
        for k in (
            "llm_calls",
            "live_investigations",
            "live_pairs",
            "tokens_in",
            "tokens_out",
            "cached",
        )
    }
    run = {**tot, "model": model, "wall_s": time.time() - t0, "work_db": str(work),
           "max_context_tokens": max(r["context_tokens"] for r in rows)}  # fmt: skip
    v1: dict[str, str] = {}
    p1 = out_dir / "triage_report.json"
    if p1.exists():
        v1 = {r["id"]: r["predicted"] for r in json.loads(p1.read_text(encoding="utf-8"))["rows"]}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "triage2_report.md").write_text(render_report(rows, m, run, v1), encoding="utf-8")
    (out_dir / "triage2_report.json").write_text(
        mask(json.dumps({"metrics": m, "run": run, "rows": rows}, indent=1)), encoding="utf-8"
    )
    if not only:
        write_combined(out_dir, rows, m, run)
    return {"metrics": m, "run": run, "rows": rows}
