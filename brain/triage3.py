"""Triager v3: the label is a deterministic rule over brain facts, the model never outputs it.

The model does two things per report, both cached: (a) it maps the report to a behaviour claim
(subject, predicate, expected value, reported actual value, keywords, optionally one endpoint with
the status the reporter expects) and (b) triage2's gate decides whether a live reproduction is
possible and writes its goal. Everything after that is code.

Rules, in this order, first one that fires wins. Thresholds are fixed here before the held-out run
(MIN_TOPIC 3, MIN_DUP_TOPIC 4, SIDE_MIN 2, OBJ_MARGIN 1). A "side" is the stems only the expected
text has, or only the reported text has; an object leans to a side when it shares at least
SIDE_MIN of its stems and beats the other side by OBJ_MARGIN. A fact is on topic when its subject
shares a stem with the claim and subject, predicate words and object share at least MIN_TOPIC.

1. regression. The behaviour was OK at R1 and is broken at R2.
   a. static: an on-topic fact retired at R1 (valid R1..R1) whose object leans to the expected
      side, and a fact with the same subject and predicate starting at R2 whose object leans to
      the reported side. Needs no live run.
   b. live: only when (a) found nothing and the gate says the report is reproducible. Both
      releases are run once, the observations become facts created_by=live
      (triage2.write_live_facts), and the decision reads those facts. It needs a claim endpoint,
      and the goal sent to the investigator ends with a request to call that endpoint, so both
      releases observe it. The endpoint's observed_response facts must contain the expected
      status at R1 and, while R2 observed the endpoint, not at R2. observed_finding facts are
      free text worded differently per release and never decide (a first version used them and
      produced false regressions).
2. expected. An on-topic fact valid at R2 that is documented or a maintainer's stated intent
   (evidence from a doc source, or predicate intended_behavior with doc, issue or pr evidence)
   whose object leans to the reported side.
3. duplicate. An on-topic reported_issue fact valid at R1 or R2 with issue evidence (not a fix pr),
   on topic by MIN_DUP_TOPIC, whose object shares SIDE_MIN stems with the reported side.
4. otherwise bug_not_regression.

The report's own issue and every fact that has it as evidence are excluded from all rules. Every
bug keeps a trace: the rule that fired, the fact ids that supported it, and what each rule saw.
The held-out set is run once; see run_set and check_frozen."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from brain import db, triage, triage2
from brain.agent import LLMFn, default_llm, parse_json
from brain.live import investigator as inv_mod
from brain.redact import mask
from brain.retrieve import _STOP, HINT_KINDS, endpoint_hints, release_ok

MIN_TOPIC = 3  # shared stems between the claim and a fact's subject, predicate words and object
MIN_DUP_TOPIC = 4  # a duplicate must be a closer match, v1 over-called it
SIDE_MIN = 2  # the object must share this many stems with the side it is matched to
OBJ_MARGIN = 1  # and beat the other side by at least this many
EVAL = db.ROOT / "eval"
HOLDOUT_OUT = "triage3_holdout.json"
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
LABEL_ORDER = ("regression", "expected", "duplicate", "bug_not_regression")

CLAIM_SYSTEM = (
    "You turn one bug report into a behaviour claim for a knowledge base lookup. You never judge "
    "the report: no label, no opinion on whether it is a bug. Reply with JSON only."
)
CLAIM_SCHEMA = (
    '{"subject": "the thing the report is about, a few words", '
    '"predicate": "the behaviour in question, a few words", '
    '"expected": "what the reporter says should happen, one short sentence", '
    '"actual": "what the reporter says happens instead, one short sentence", '
    '"keywords": ["up to 6 words for the feature or entity as docs or code would name it"], '
    '"endpoint": null or {"method": "GET|POST|PUT|PATCH|DELETE", "path": "/api/v1/... with {id} '
    'for ids", "actor": "admin|alice|bob|guest", "expected_status": 200}}'
)


def claim_prompt(bug: dict[str, Any]) -> str:
    """Only the masked report fields reach the model."""
    return (
        "Map this bug report to a behaviour claim. expected and actual are the reporter's words, "
        "not yours. endpoint is the single REST call whose status would show the expected "
        "behaviour (for example a GET that must answer 404 after a delete, or 200 when it must "
        "work), or null when the report is about a page, a client or anything else.\n\n"
        f"Bug report:\n{triage.report_text(bug)}\n\nReply with JSON: {CLAIM_SCHEMA}"
    )


@dataclass
class Claim:
    subject: str
    predicate: str
    expected: str
    actual: str
    keywords: list[str]
    endpoint: dict[str, Any] | None = None

    def core(self) -> set[str]:
        return stems(" ".join([self.subject, self.predicate, *self.keywords]))


def parse_claim(text: str) -> Claim | None:
    """None when the reply has no subject or neither side of the behaviour."""
    raw = parse_json(text) or {}
    s = {k: " ".join(str(raw.get(k, "")).split())[:240] for k in
         ("subject", "predicate", "expected", "actual")}  # fmt: skip
    if not s["subject"] or not (s["expected"] or s["actual"]):
        return None
    kw = raw.get("keywords")
    kws = [str(k)[:40] for k in kw][:6] if isinstance(kw, list) else []
    ep = raw.get("endpoint")
    endpoint = None
    if isinstance(ep, dict):
        method = str(ep.get("method", "")).upper()
        path = str(ep.get("path", ""))
        st = ep.get("expected_status")
        if method in METHODS and path.startswith("/") and isinstance(st, int) and 100 <= st < 600:
            endpoint = {"method": method, "path": path, "expected_status": st,
                        "actor": str(ep.get("actor", "")).lower()}  # fmt: skip
    return Claim(s["subject"], s["predicate"], s["expected"], s["actual"], kws, endpoint)


# ---- stems ----------------------------------------------------------------------------------
def _stem(w: str) -> str:
    """Light suffix strip so delete, deleted, deleting and deletes meet."""
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    for suf in ("ing", "ed", "es", "s"):
        keep = 3 if suf == "s" else 4
        if w.endswith(suf) and not w.endswith("ss") and len(w) - len(suf) >= keep:
            w = w[: -len(suf)]
            break
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def stems(text: str) -> set[str]:
    """Content stems: stop words, the generic words of every report and numbers are dropped."""
    out: set[str] = set()
    for w in re.findall(r"[A-Za-z0-9]+", text.lower()):
        s = _stem(w)
        if len(s) >= 3 and w not in _STOP and s not in triage2.GENERIC and not s.isdigit():
            out.add(s)
    return out


# ---- facts ----------------------------------------------------------------------------------
@dataclass
class Fact:
    id: int
    subj: str
    pred: str
    obj: str
    vf: str | None
    vt: str | None
    created_by: str
    ev: list[str] = field(default_factory=list)

    def text(self) -> str:
        return f"{self.subj} | {self.pred} | {self.obj}"

    def holds_at(self, rel: str) -> bool:
        return release_ok(self.vf, self.vt, rel)

    def types(self) -> set[str]:
        return {e.split(":", 1)[0] for e in self.ev}


def load_facts(con: sqlite3.Connection, own_issue: int) -> list[Fact]:
    """All non-live facts minus those that cite the report's own issue."""
    ev: dict[int, list[str]] = {}
    for fid, sid in con.execute("SELECT fact_id, source_id FROM fact_evidence ORDER BY rowid"):
        ev.setdefault(fid, []).append(sid)
    own = f"issue:#{own_issue}"
    out: list[Fact] = []
    for r in con.execute("SELECT id, subj, pred, obj, valid_from, valid_to, created_by FROM fact "
                         "WHERE created_by != ? ORDER BY id", (triage2.LIVE_BY,)):  # fmt: skip
        if own not in ev.get(r[0], []):
            out.append(Fact(*r, ev=ev.get(r[0], [])))
    return out


def load_live(con: sqlite3.Connection, run: str) -> list[Fact]:
    """Facts written by this report's own live pair."""
    rows = con.execute(
        "SELECT f.id, f.subj, f.pred, f.obj, f.valid_from, f.valid_to, f.created_by FROM fact f "
        "WHERE f.created_by = ? AND EXISTS (SELECT 1 FROM fact_evidence e WHERE e.fact_id = f.id "
        "AND e.source_id LIKE ?) ORDER BY f.id", (triage2.LIVE_BY, f"live:%:{run}:%")
    ).fetchall()  # fmt: skip
    return [Fact(*r) for r in rows]


# ---- rules ----------------------------------------------------------------------------------
def _sides(c: Claim) -> tuple[set[str], set[str]]:
    """Stems only the expected side has, and stems only the reported side has. Words both sides
    share say what the behaviour is about, not which way it goes."""
    e, a = stems(c.expected), stems(c.actual)
    return e - a, a - e


def _topic(f: Fact, core: set[str]) -> int:
    """Shared stems of subject, predicate words and object with the claim's subject side. A fact
    whose subject shares nothing with the claim scores 0: an object that merely echoes the
    expected value must not make a fact about something else look on topic."""
    if not stems(f.subj) & core:
        return 0
    return len(stems(f"{f.subj} {f.pred.replace('_', ' ')} {f.obj}") & core)


def _fires(ids: list[int], why: str) -> dict[str, Any] | None:
    return {"fact_ids": ids, "why": why} if ids else None


def _leans(obj: str, win: set[str], lose: set[str]) -> bool:
    """The object matches the `win` side by at least SIDE_MIN stems and beats `lose` by
    OBJ_MARGIN."""
    o = stems(obj)
    return len(o & win) >= SIDE_MIN and len(o & win) - len(o & lose) >= OBJ_MARGIN


def rule_static_regression(c: Claim, facts: list[Fact]) -> dict[str, Any] | None:
    """A pair of facts about the same subject and predicate: the R1 one (retired at R1) states
    the expected behaviour and the R2 one (valid at R2) states the reported behaviour."""
    e, a = _sides(c)
    core = c.core()
    hit: list[int] = []
    for old in facts:
        if old.vf != "R1" or old.vt != "R1" or _topic(old, core) < MIN_TOPIC:
            continue
        if not _leans(old.obj, e, a):
            continue
        new = [f for f in facts if (f.subj, f.pred) == (old.subj, old.pred) and f.holds_at("R2")
               and f.vf == "R2" and _leans(f.obj, a, e)]  # fmt: skip
        if new:
            hit += [old.id, *[f.id for f in new]]
    return _fires(hit, "R1 fact states the expected behaviour, its R2 successor the reported one")


def _norm_path(p: str) -> str:
    base = triage2._template(p.split("?", 1)[0])
    return re.sub(r"\{[^}]*\}", "{id}", base).rstrip("/")


def _endpoint_facts(c: Claim, live: list[Fact]) -> list[Fact]:
    ep = c.endpoint or {}
    key = f"{ep['method']} {_norm_path(ep['path'])}"
    out = []
    for f in live:
        if f.pred != triage2.PRED_RESPONSE:
            continue
        what = f.subj.rsplit(" as ", 1)[0]
        m, _, p = what.partition(" ")
        if f"{m} {_norm_path(p)}" == key:
            out.append(f)
    return out


def rule_live_regression(c: Claim, live: list[Fact]) -> dict[str, Any] | None:
    """OK at R1 and broken at R2, read from the observed_response facts of this report. Needs a
    claim endpoint. observed_finding facts are free text worded differently per release, so
    they never decide."""
    if not c.endpoint:
        return None
    fs = _endpoint_facts(c, live)
    ok = f"status {c.endpoint['expected_status']}"
    r1_ok = [f for f in fs if f.obj == ok and f.holds_at("R1")]
    r2_ok = [f for f in fs if f.obj == ok and f.holds_at("R2")]
    r2_seen = [f for f in fs if f.holds_at("R2")]
    if r1_ok and r2_seen and not r2_ok:
        return _fires([f.id for f in [*r1_ok, *r2_seen]],
                      f"endpoint answered {ok} at R1 and not at R2")  # fmt: skip
    return None


def rule_expected(c: Claim, facts: list[Fact]) -> dict[str, Any] | None:
    e, a = _sides(c)
    core = c.core()
    hit = []
    for f in facts:
        if not f.holds_at("R2") or _topic(f, core) < MIN_TOPIC:
            continue
        t = f.types()
        intent = ("doc" in t) or (f.pred == "intended_behavior" and t & {"doc", "issue", "pr"})
        if not intent:
            continue
        if _leans(f.obj, a, e):
            hit.append(f.id)
    return _fires(hit, "a documented or stated-intent fact matches the reported behaviour")


def rule_duplicate(c: Claim, facts: list[Fact]) -> dict[str, Any] | None:
    _, a = _sides(c)
    core = c.core()
    hit = []
    for f in facts:
        if f.pred != "reported_issue" or not (f.holds_at("R1") or f.holds_at("R2")):
            continue
        if "issue" not in f.types():  # a fix pr describing a bug is not another report of it
            continue
        if _topic(f, core) >= MIN_DUP_TOPIC and len(stems(f.obj) & a) >= SIDE_MIN:
            hit.append(f.id)
    return _fires(hit, "another issue's reported_issue fact matches the claim")


def decide(c: Claim, facts: list[Fact], live: list[Fact], static_reg: dict[str, Any] | None
           ) -> dict[str, Any]:  # fmt: skip
    """First rule that fires wins. Returns label, rule and the trace of every rule."""
    trace: dict[str, Any] = {"regression_static": static_reg}
    trace["regression_live"] = None if static_reg else rule_live_regression(c, live)
    trace["expected"] = rule_expected(c, facts)
    trace["duplicate"] = rule_duplicate(c, facts)
    for label, key in (("regression", "regression_static"), ("regression", "regression_live"),
                       ("expected", "expected"), ("duplicate", "duplicate")):  # fmt: skip
        if trace[key]:
            return {"label": label, "rule": key, "fact_ids": trace[key]["fact_ids"],
                    "why": trace[key]["why"], "trace": trace}  # fmt: skip
    return {"label": "bug_not_regression", "rule": "default", "fact_ids": [],
            "why": "no rule fired", "trace": trace}  # fmt: skip


def goal_with_check(goal: str, ep: dict[str, Any]) -> str:
    """Both releases must observe the endpoint the rule reads, or a missing R2 call would leave
    the comparison empty. Says nothing about the status that is expected."""
    who = f" as {ep['actor']}" if ep.get("actor") else ""
    return (f"{goal} Last, send {ep['method']} {ep['path']}{who} for the resource this is about "
            "and note the status it answers.")


# ---- one bug --------------------------------------------------------------------------------
def triage_bug3(
    bug: dict[str, Any], db_path: str | Path, llm_fn: LLMFn,
    investigate_fn: triage2.InvestigateFn, inv_llm: inv_mod.LLMFn | None = None,
    retriever_factory: triage2.RetrieverFactory = triage2._retriever,
) -> dict[str, Any]:  # fmt: skip
    """db_path must be a scratch copy: live facts are written to it."""
    if Path(db_path).resolve() == db.DEFAULT_DB.resolve():
        raise ValueError("triage v3 writes live facts, give it a copy of brain.db, not brain.db")
    t0 = time.time()
    c = triage2.Counters()
    live_info: dict[str, Any] = {"gated": False, "reproducible": None, "investigated": False,
                                 "facts": 0, "error": None, "goal": None}  # fmt: skip
    claim = parse_claim(c.ask(llm_fn, claim_prompt(bug), CLAIM_SYSTEM).text)
    base = {"id": bug["id"], "issue_number": bug["issue_number"], "url": bug["url"],
            "title": bug["title"], "reference": bug["reference_label"]}  # fmt: skip
    if claim is None:
        c.wall_s = time.time() - t0
        return {**base, "predicted": "unparsed", "rule": "no_claim", "fact_ids": [],
                "why": "the model gave no usable claim", "claim": None, "trace": {},
                "live": live_info, "counters": c.as_dict()}  # fmt: skip
    con = db.connect(db_path)
    try:
        facts = load_facts(con, int(bug["issue_number"]))
    finally:
        con.close()
    static_reg = rule_static_regression(claim, facts)
    run = triage2.run_id_for(bug)
    if static_reg is None:
        live_info["gated"] = True
        gate = triage2.parse_gate(c.ask(llm_fn, triage2.gate_prompt(bug), triage2.GATE_SYSTEM).text)
        live_info["reproducible"], live_info["goal"] = gate["reproducible"], gate["goal"]
        if gate["reproducible"]:
            r = retriever_factory(db_path, False)
            try:
                hints = endpoint_hints(r.text(triage._query(bug), [triage.RELEASE],
                                              kinds=list(HINT_KINDS), limit=6))  # fmt: skip
            finally:
                r.close()
            if claim.endpoint:
                hints = [f"{claim.endpoint['method']} {claim.endpoint['path']}", *hints][:10]
                gate = {**gate, "goal": goal_with_check(gate["goal"], claim.endpoint)}
                live_info["goal"] = gate["goal"]
            invs = triage2.live_pair(bug, gate, hints, c, investigate_fn, inv_llm)
            live_info["investigated"] = True
            live_info["error"] = next((i.error for i in invs.values() if i.error), None)
            con = db.connect(db_path)
            try:
                live_info["facts"] = len(triage2.write_live_facts(con, run, invs, gate["goal"]))
            finally:
                con.close()
    live: list[Fact] = []
    if live_info["investigated"]:
        con = db.connect(db_path)
        try:
            live = load_live(con, run)
        finally:
            con.close()
    d = decide(claim, facts, live, static_reg)
    c.wall_s = time.time() - t0
    return {**base, "predicted": d["label"], "rule": d["rule"], "fact_ids": d["fact_ids"],
            "why": d["why"], "claim": claim.__dict__, "trace": d["trace"],
            "live": live_info, "counters": c.as_dict()}  # fmt: skip


# ---- frozen sets and runs -------------------------------------------------------------------
def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check_frozen(eval_dir: Path = EVAL) -> None:
    """Refuse to run when either frozen set differs from its recorded hash."""
    for data, frozen in (("bugs.json", "FROZEN_BUGS"), ("bugs_holdout.json", "FROZEN_BUGS_HOLDOUT")):
        want = (eval_dir / frozen).read_text(encoding="utf-8").split()[0]
        if _sha(eval_dir / data) != want:
            raise SystemExit(f"{data} does not match {frozen}; refusing to run")


SETS = {"dev": "bugs.json", "holdout": "bugs_holdout.json"}


def run_set(
    set_name: str, src_db: str | Path | None = None, work_db: Path | None = None,
    llm_fn: LLMFn | None = None, model: str = "sonnet", out_dir: Path | None = None,
    investigate_fn: triage2.InvestigateFn | None = None, inv_llm: inv_mod.LLMFn | None = None,
    only: list[str] | None = None, eval_dir: Path = EVAL,
    retriever_factory: triage2.RetrieverFactory = triage2._retriever,
) -> dict[str, Any]:  # fmt: skip
    """Bugs one after another (live runs share docker). The holdout can be run once: a second
    call finds out/triage3_holdout.json and stops."""
    if set_name not in SETS:
        raise SystemExit(f"--set is one of {sorted(SETS)}")
    check_frozen(eval_dir)
    out_dir = out_dir or triage.OUT
    target = out_dir / (HOLDOUT_OUT if set_name == "holdout" else "triage3_dev.json")
    if set_name == "holdout" and (target.exists() or only):
        raise SystemExit("the held-out set is run once, on all bugs; out/triage3_holdout.json exists")
    bugs = json.loads((eval_dir / SETS[set_name]).read_text(encoding="utf-8"))
    if only:
        bugs = [b for b in bugs if b["id"] in only]
    fn = llm_fn or default_llm(model)
    inv_fn = investigate_fn or inv_mod.investigate
    il = inv_llm if inv_llm is not None else (inv_mod.default_llm() if investigate_fn is None
                                              else None)  # fmt: skip
    work = triage2.copy_db(src_db or db.DEFAULT_DB, work_db or _scratch(set_name))
    t0 = time.time()
    rows = [triage_bug3(b, work, fn, inv_fn, il, retriever_factory) for b in bugs]
    m = triage.metrics(rows)
    keys = ("llm_calls", "live_investigations", "live_pairs", "tokens_in", "tokens_out", "cached")
    run = {k: sum(r["counters"][k] for r in rows) for k in keys}
    run |= {"model": model, "wall_s": round(time.time() - t0, 1), "set": set_name, "n": len(rows)}
    res = {"metrics": m, "run": run, "rows": rows}
    out_dir.mkdir(parents=True, exist_ok=True)
    if not only:
        target.write_text(mask(json.dumps(res, indent=1)), encoding="utf-8")
    return res


def _scratch(set_name: str) -> Path:
    p = triage2.scratch_db()
    return p.with_name(f"triage_v3_{set_name}.db")


# ---- report ---------------------------------------------------------------------------------
def confusion(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    labs = [*triage.LABELS, "unparsed"]
    return {r: {p: sum(1 for x in rows if x["reference"] == r and x["predicted"] == p)
                for p in labs} for r in triage.LABELS}  # fmt: skip


def _f(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def _ids(r: dict[str, Any]) -> str:
    return ",".join(f"fact:{i}" for i in r["fact_ids"][:4]) or "none"


def _label_table(m: dict[str, Any]) -> list[str]:
    out = ["| label | ref n | predicted n | correct | precision | recall |", "|---|---|---|---|---|---|"]
    for lab, p in m["per_label"].items():
        out.append(f"| {lab} | {p['reference']} | {p['predicted']} | {p['tp']} "
                   f"| {_f(p['precision'])} | {_f(p['recall'])} |")  # fmt: skip
    return out


def _cost(run: dict[str, Any]) -> str:
    return (f"{run['llm_calls']} model calls ({run['cached']} cached, investigator steps "
            f"included), {run['live_investigations']} live investigations in {run['live_pairs']} "
            f"pairs, {run['tokens_in']} input and {run['tokens_out']} output tokens, "
            f"{run['wall_s']:.0f} s wall, model {run['model']}.")  # fmt: skip


def _bug_table(rows: list[dict[str, Any]]) -> list[str]:
    out = ["| bug | reference | v3 | match | rule | facts | live | why |",
           "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in rows:
        lv = r["live"]
        state = "pair" if lv["investigated"] else ("not reproducible" if lv["gated"] else "static")
        t = f"[{r['id']} #{r['issue_number']}]({r['url']})"
        out.append(f"| {t} | {r['reference']} | {r['predicted']} "
                   f"| {'yes' if r['predicted'] == r['reference'] else 'no'} | {r['rule']} "
                   f"| {_ids(r)} | {state} | {triage._cell(r['why'])} |")  # fmt: skip
    return out


HOLDOUT_CAVEAT = (
    "Caveats: n = 8, so one bug moves accuracy by 12.5 points and per-label recall is noisy "
    "(two regressions: one miss moves regression recall by 50 points). The two regression labels "
    "are weak: #6316 regressed and was fixed inside one release candidate (no tag was released "
    "broken, reported against main), and #6119 is a regression against v0.29.1, not against R1. "
    "There is no duplicate item, so duplicate is untested here. No item has a live repro of its "
    "own."
)
SEEN_NOTE = (
    "All three were run on these same 21. v1 was designed first. v2 and v3 were designed after I "
    "had seen v1's results and failures on these bugs, and v3's thresholds were checked against "
    "them, so the v2 and v3 numbers here are optimistic and are not a generalisation estimate. "
    "The held-out table above is the only unseen number."
)
LABEL_HEAD = (
    "| label | ref n | v1 recall | v1 precision | v2 recall | v2 precision | v3 recall "
    "| v3 precision |"
)
RULES_NOTE = (
    "Rule order is regression (static fact, then live pair), expected, duplicate, otherwise "
    "bug_not_regression. Thresholds: MIN_TOPIC 3, MIN_DUP_TOPIC 4, SIDE_MIN 2, OBJ_MARGIN 1. Full per-bug "
    "traces, claims and counters are in out/triage3_report.json."
)


DEFAULT_NOTE = (
    "Where no rule fires the label is the default, so recall of the default class is high by "
    "construction and says nothing."
)
FIRST_NOTE = (
    "It used MIN_TOPIC 2, MIN_DUP_TOPIC 3, no SIDE_MIN, an unpaired static rule and a findings "
    "rule, and over-fired on generic words (share, link, attachment). I read its traces, then "
    "tightened the thresholds, paired the static rule, dropped the findings rule, kept fix prs "
    "out of duplicate, and added the endpoint check to the live goal. The table below is the "
    "second pass, still on these seen 21."
)


def render_report(dev: dict[str, Any], hold: dict[str, Any] | None, v1: dict[str, Any] | None,
                  v2: dict[str, Any] | None, first: dict[str, Any] | None = None) -> str:  # fmt: skip
    out = ["# Triage v3: deterministic rules over brain facts", ""]
    if hold:
        m = hold["metrics"]
        counts = {k: sum(1 for r in hold["rows"] if r["reference"] == k) for k in triage.LABELS}
        top = max(counts.values())
        tied = sorted(k for k, v in counts.items() if v == top)
        names = " or ".join(f"`{t}`" for t in tied)
        head = (f"Accuracy {m['correct']}/{m['n']} = {m['accuracy']:.1%}. Majority baseline "
                f"({names}, {top} of {m['n']} each) {top}/{m['n']} = {top / m['n']:.1%}.")
        out += ["## Headline: v3 on the held-out 8 (run once)", "", head, ""]
        out += _label_table(m)
        out += ["", "Confusion matrix (rows reference, columns predicted):", "",
                "| reference | " + " | ".join([*triage.LABELS, "unparsed"]) + " |",
                "|---|" + "---|" * (len(triage.LABELS) + 1)]  # fmt: skip
        for r, cells in confusion(hold["rows"]).items():
            out.append(f"| {r} | " + " | ".join(str(v) for v in cells.values()) + " |")
        fired: dict[str, int] = {}
        for r in hold["rows"]:
            fired[r["rule"]] = fired.get(r["rule"], 0) + 1
        out += ["", f"Rules that fired: {fired}. {DEFAULT_NOTE}", "", HOLDOUT_CAVEAT, "",
                _cost(hold["run"]), ""]
        out += _bug_table(hold["rows"])
        out.append("")
    else:
        out += ["The held-out run has not happened yet.", ""]
    out += ["## v1, v2 and v3 on the 21 bugs of eval/bugs.json (all three seen)", "",
            SEEN_NOTE, "", "| | v1 | v2 | v3 |", "|---|---|---|---|"]
    md = dev["metrics"]
    for name, key in (("accuracy", "accuracy"),):
        cells = [f"{x['correct']}/{x['n']} = {x[key]:.1%}" if x else "n/a" for x in (v1, v2, md)]
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    out.append(f"| majority baseline (always `{md['majority_label']}`) | "
               + " | ".join([f"{md['majority_correct']}/{md['n']} = {md['majority_baseline']:.1%}"] * 3)
               + " |")  # fmt: skip
    out += ["", LABEL_HEAD, "|---|---|---|---|---|---|---|---|"]
    for lab in triage.LABELS:
        cells = []
        for x in (v1, v2, md):
            p = x["per_label"][lab] if x else None
            cells += [_f(p["recall"]) if p else "n/a", _f(p["precision"]) if p else "n/a"]
        out.append(f"| {lab} | {md['per_label'][lab]['reference']} | " + " | ".join(cells) + " |")
    out += ["", "v3 on the 21: " + _cost(dev["run"]), ""]
    if first:
        fm = first["metrics"]
        by = {lab: p["predicted"] for lab, p in fm["per_label"].items()}
        head = (f"First pass on these 21, before any change (kept in out/triage3_dev_first.json): "
                f"{fm['correct']}/{fm['n']} = {fm['accuracy']:.1%}, predicted {by}. {FIRST_NOTE}")
        out += [head, ""]
    out += _bug_table(dev["rows"])
    out += ["", RULES_NOTE, ""]
    return "\n".join(out)


def write_report(out_dir: Path | None = None) -> Path:
    """out/triage3_report.md and .json from whatever runs exist, plus a pointer in the v1/v2
    report."""
    out_dir = out_dir or triage.OUT

    def load(name: str) -> dict[str, Any] | None:
        p = out_dir / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    dev, hold = load("triage3_dev.json"), load(HOLDOUT_OUT)
    if dev is None:
        raise SystemExit("run the dev set first: brain triage --v3 --set dev")
    v1, v2 = load("triage_report.json"), load("triage2_report.json")
    first = load("triage3_dev_first.json")
    m1, m2 = (v1 or {}).get("metrics"), (v2 or {}).get("metrics")
    (out_dir / "triage3_report.md").write_text(
        mask(render_report(dev, hold, m1, m2, first)), encoding="utf-8")
    (out_dir / "triage3_report.json").write_text(mask(json.dumps({
        "dev_seen": dev, "dev_first_pass": first, "holdout": hold, "v1_metrics": m1,
        "v2_metrics": m2}, indent=1)),
        encoding="utf-8")  # fmt: skip
    md = out_dir / "triage_report.md"
    pointer = "See out/triage3_report.md for v3 and the held-out run. The v1 and v2 tables follow.\n\n"
    if md.exists():
        t = md.read_text(encoding="utf-8")
        if not t.startswith("See out/triage3_report.md"):
            md.write_text(pointer + t, encoding="utf-8")
    return out_dir / "triage3_report.md"
