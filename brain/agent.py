from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from brain import db, llm
from brain.live.investigator import NotAvailable
from brain.ontology import RANK_DOES, source_type
from brain.pack import BUDGET_ANSWER, Item, Packed, pack
from brain.redact import mask
from brain.retrieve import (
    LIVE_PER_QUESTION,
    ROUTES,
    Hit,
    Retriever,
    base_conf,
    endpoint_hints,
    terms,
)

MIN_CLAIM_CONF = 0.6
MAX_ROUTES_PER_ROUND = 4
MAX_CLAIMS = 5
MAX_CLAIMS_MULTI = 8  # a question with three or more parts; the gold answers have up to 8 claims
MULTI_PART = 3
MAX_IDS_PER_CLAIM = 4  # the first dev run listed 13 evidence lines for one answer
PLANNER_VIEW_BUDGET = 2500
ANSWER_STATUSES = ("answer", "unknown", "ask_human")
RELEASE_NAMES = {"R1": "Memos 0.30.0", "R2": "Memos 0.31.0"}
ROLES = ("guest", "alice", "bob", "admin")  # the actors the live capture used


@dataclass
class LLMOut:
    text: str
    cached: bool = False
    wall_s: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0


# llm_fn(prompt, system) -> str | LLMOut. Tests pass a fake, the real one goes through brain.llm.
LLMFn = Callable[[str, str], "str | LLMOut"]


def default_llm(model: str, repeat: int = 0) -> LLMFn:
    def run(prompt: str, system: str) -> LLMOut:
        # a repeat must not be a cache hit of repeat 0, or the repeats measure nothing
        p = prompt if repeat == 0 else f"{prompt}\n\n(independent attempt #{repeat + 1})"
        text = llm.call(model, p, system=system, json_mode=True)
        s = llm.last_call()
        return LLMOut(text, bool(s.get("cached")), float(s.get("wall_s", 0.0)),
                      int(s.get("tokens_in", 0) or 0), int(s.get("tokens_out", 0) or 0))  # fmt: skip

    return run


@dataclass(frozen=True)
class Config:
    no_graph: bool = False
    no_live: bool = False
    no_memory: bool = False
    model: str = "sonnet"
    max_rounds: int = 3
    budget: int = BUDGET_ANSWER

    @property
    def name(self) -> str:
        if self.no_graph:
            return "no-graph"
        if self.no_live:
            return "no-live"
        if self.no_memory:
            return "no-memory"
        return "full"


def config_from_name(name: str) -> Config:
    names = {"full": {}, "no-graph": {"no_graph": True}, "no-live": {"no_live": True},
             "no-memory": {"no_memory": True}}  # fmt: skip
    if name not in names:
        raise ValueError(f"unknown config {name!r}, expected one of {sorted(names)}")
    return Config(**names[name])


# ---------------------------------------------------------------- pre-classifier ----------------
_R1 = (
    r"\b(as of (the )?(old|r1|0\.30|first)|(the |in the |on the )?old (release|version)|0\.30|r1)\b"
)
_R2 = r"\b(new (release|version)|0\.31|r2|after (the )?upgrad\w*|upgrad\w*|26\.\d+)\b"
_ROLE_PATTERNS = {
    "guest": r"\b(guest|anonymous|not signed in|isn'?t signed in|signed out|visitor|stranger|"
    r"no account|without (an )?account|who isn'?t signed in)\b",
    "admin": r"\b(instance admin|admin|administrator)\b",
    "space_admin": r"\b(space admin|admin of (our|the|my) \w+ space)\b",
    "member": r"\b(member|ordinary|signed-in|signed in)\b",
}


def preclassify(question: str) -> dict[str, Any]:
    """Cheap rules, no model. The result is shown to the planner as hints and written to the trace."""
    s = question.lower()
    time_tags: list[str] = []
    if re.search(_R1, s):
        time_tags.append("as_of_r1")
    if re.search(r"\b0\.31|r2\b|new (release|version)", s):
        time_tags.append("in_r2")
    for tag, pat in {
        "now": r"\b(now|currently|today|at the moment)\b",
        "latest": r"\b(latest|newest|current release)\b",
        "changed": r"\b(changed?|different|differs?|compared|fixed|still work|still|no longer)\b",
        "since": r"\b(since|after upgrad\w*|upgrad\w*)\b",
        "between": r"\bbetween\b",
    }.items():
        if re.search(pat, s):
            time_tags.append(tag)
    # scenario wording ("try ...", "script N ...", "alice archives ... can bob still ...") asks for
    # something only a running instance shows; the dev baseline planned live too late for these
    live = bool(
        re.search(
            r"\b(what happens (if|when|to)|what if|when i\b|after i\b|if i\b|try|tries|script\w*|"
            r"upload\w*|flips?|switches|in a row|the very same|archives|place|each try|verify|"
            r"observe|actually (do|does|happen\w*|work\w*))\b",
            s,
        )
    )
    conflict_cue = bool(
        re.search(
            r"\b(docs? (say|says|tell|tells)|says?|tells? me|but|actually|contradict\w*|yet|"
            r"can'?t find|however|supposed to|though)\b",
            s,
        )
    )
    roles = [r for r, pat in _ROLE_PATTERNS.items() if re.search(pat, s)]
    if "space_admin" in roles and "admin" in roles:
        roles.remove("admin")
    both = ("as_of_r1" in time_tags and ("in_r2" in time_tags or "changed" in time_tags)) or (
        "since" in time_tags and "as_of_r1" in time_tags
    )
    return {
        "time": time_tags, "live_hint": live, "conflict_cue": conflict_cue, "roles": roles,
        "both_releases_hint": both,
    }  # fmt: skip


_PROCEDURE = (
    r"\b(how (do|can|should|would|could) (i|we)\b|how to\b|where (exactly )?(is|do i|can i)\b|"
    r"what are the steps|walk me through)"
)


def is_procedure(question: str) -> bool:
    """A how-do-I question. The click path lives in screenshot captions, which the planner
    rarely searched (0 to 1 image calls on the dev procedure questions)."""
    return bool(re.search(_PROCEDURE, question.lower()))


# ---------------------------------------------------------------- JSON helpers ------------------
def parse_json(text: str) -> dict[str, Any] | None:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        v = json.loads(t[a : b + 1])
    except json.JSONDecodeError:
        return None
    return v if isinstance(v, dict) else None


def _mask_obj(o: Any) -> Any:
    if isinstance(o, str):
        return mask(o)
    if isinstance(o, list):
        return [_mask_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: _mask_obj(v) for k, v in o.items()}
    return o


# ---------------------------------------------------------------- prompts -----------------------
PLANNER_SYSTEM = (
    "You plan evidence retrieval for questions about one product, Memos (memo visibility and "
    "sharing). You know nothing about this product beyond what retrieval returns: never answer "
    "from memory, never assume a feature exists. Reply with one JSON object only."
)
ANSWER_SYSTEM = (
    "You write answers for a product manager who is not an engineer. You know nothing about this "
    "product beyond the evidence you are given: never use prior knowledge of Memos. Reply with one "
    "JSON object only."
)

ROUTE_HELP = {
    "graph": 'known facts "subject | predicate | object" with confidence, evidence ids and any '
    "recorded conflict between sources; also procedures and probe rows ('looked for X, not "
    "found'). query = a few plain keywords.",
    "text": "full-text search over docs, tests, issues, PRs, code chunks and raw crawl request "
    "observations (GET ... as guest -> 401). query = keywords. optional "
    '"kinds": subset of [doc,test,issue,pr,ui,live_observation,code]. ui rows show what the '
    "running app really answered during the crawl and are the strongest stored evidence; their "
    "ids end in a scenario label such as expiring_share_after or list_comments_public, so a "
    'query with scenario words and kinds ["ui"] works well.',
    "image": "search the captions and page text of UI screenshots. query = keywords, optional "
    '"role": guest|alice|bob|admin.',
    "code_rg": "literal search in the source code. query = identifiers or strings separated by "
    'spaces, for example "Visibility Private checkAccess". No sentences.',
    "live": "ask a running instance. query = what to find out; set role and optionally "
    '"mode": read|act.',
}


def disabled_routes(cfg: Config, live_available: bool) -> dict[str, str]:
    out: dict[str, str] = {}
    if cfg.no_graph:
        out["graph"] = "disabled in this run"
    if cfg.no_live:
        out["live"] = "disabled in this run"
    elif not live_available:
        out["live"] = "not available in this run"
    return out


def _release_line(releases: list[str]) -> str:
    return ", ".join(f"{r} ({RELEASE_NAMES.get(r, r)})" for r in releases)


def planner_prompt(
    question: str,
    releases: list[str],
    hints: dict[str, Any],
    allowed: list[str],
    disabled: dict[str, str],
    rnd: int,
    max_rounds: int,
    view: str,
    history: list[dict[str, Any]],
    live_left: int | None = None,
) -> str:
    lines = [f"QUESTION: {question}", f"RELEASES IN SCOPE: {_release_line(releases)}"]
    lines.append(f"HINTS from a rule-based pre-classifier (may be wrong): {json.dumps(hints)}")
    lines.append("ROUTES YOU MAY USE:")
    lines += [f"- {r}: {ROUTE_HELP[r]}" for r in allowed]
    if disabled:
        lines.append("NOT AVAILABLE: " + "; ".join(f"{r} ({w})" for r, w in disabled.items()))
    if live_left is not None and "live" in allowed:
        if live_left <= 0:
            lines.append("LIVE BUDGET: used up for this question, do not plan another live route.")
        elif rnd > 1 and live_left < LIVE_PER_QUESTION:
            lines.append(
                "LIVE BUDGET: one more live investigation is available. A live route in "
                "next_routes runs with a goal built from your `missing` list, so make `missing` "
                "concrete: what to try, as which role, at which release."
            )
        else:
            lines.append(f"LIVE BUDGET: {live_left} live investigation(s) available.")
    lines.append(f"ROUND {rnd} of {max_rounds}.")
    if rnd == 1:
        lines.append(
            'Return {"routes": [{"route": ..., "query": ..., "role": optional, "why": short}], '
            '"have_enough": false, "missing": [], "next_routes": []}. Choose 2 to '
            f"{MAX_ROUTES_PER_ROUND} routes that together are likely to find evidence, for "
            "every release in scope. Use short keyword queries, not the whole question."
        )
        if hints.get("live_hint") and "live" in allowed:
            lines.append(
                "The hints say this question describes a scenario to run. Put a live route in "
                "this round (not a later one), with one goal that lists every step and the "
                "roles involved, and keep the stored-evidence routes too."
            )
    else:
        lines.append("RESULTS SO FAR (id | release | kind | confidence | text):")
        lines.append(view or "(nothing found yet)")
        lines.append("YOUR EARLIER DECISIONS: " + json.dumps(history))
        lines.append(
            'Return {"routes": [], "have_enough": bool, "missing": [what is still unknown], '
            '"next_routes": [{"route", "query", "role"?, "why"}]}. Set have_enough true when the '
            "results answer the question for every release in scope, or show that the thing the "
            "question asks about is absent (a not_found probe). Otherwise give next_routes with "
            "queries you have not tried yet; do not repeat a route+query. If the question asks "
            "to try, verify or observe behaviour, the results do not show the needed fact at the "
            "release it needs (absent, or confidence below 0.6) and a live investigation is "
            "still available, do not set have_enough: put a live route in next_routes."
        )
    return "\n".join(lines)


def answer_prompt(question: str, releases: list[str], hints: dict[str, Any], packed: Packed) -> str:
    return f"""QUESTION: {question}
RELEASES IN SCOPE: {_release_line(releases)}
HINTS: {json.dumps(hints)}

EVIDENCE. Every line starts with [ids]; cite only ids that appear in these brackets. A FACT line
is a stored fact with confidence; a NOT FOUND line records that a probe looked for something in a
live instance and it was not there. Source type rank, strongest first: live observation, test,
code, docs, issue.
{packed.text or "(no evidence found)"}

RULES
- Use only the evidence above. If it does not cover the question, status is "unknown" and
  "missing" says what is missing.
- Each claim is one plain sentence naming the release it is about, with the evidence ids that
  support it. Do not write a claim you cannot support with an id.
- The question may presuppose something that is not true. Say so when the evidence shows it.
- If sources disagree and one outranks the other (live over docs, etc.), answer with the stronger
  one and describe the disagreement in "conflict_note". A CONFLICT marker on a line tells you the
  stored conflict. If two sources of the same rank disagree and nothing settles it, set status
  "ask_human" and write an "ab_question" naming the two options (A: ..., B: ...).
- If a NOT FOUND line shows the feature or setting is absent and nothing in the evidence claims
  it exists, status is "unknown", and one claim states "I looked and it is not there" citing the
  probe id. If a doc says it exists but the probe shows it does not, the status is "answer": say
  it is not there and put the doc disagreement in conflict_note.
- If the question asks WHAT or WHICH things exist and a NOT FOUND line shows there are none in this
  release, status is "answer": say there are none, citing the probe id. Use "unknown" for a "how
  do I" or "where is the setting" question about something that does not exist.
- If two pieces of code of the same rank apply different rules to the same case and no live
  observation tests that exact case, status is "ask_human" with an ab_question naming both
  readings, with one claim per piece of code.
- conflict_note is for a disagreement between sources that bears on THIS question and is visible in
  the evidence. Leave it empty otherwise; do not mention old issues unless they are the point.
- First list "sub_questions": every separate thing the question asks (each question mark, each
  "and" part, each person or release it names). Then write at least one claim for each
  sub-question the evidence covers, in the same order. A sub-question the evidence does not
  cover goes into "missing", not into a claim.
- Cite the one to three most direct ids per claim (the exact request line that shows the result),
  at most five claims (eight when there are three or more sub-questions), and no ids that merely
  sit nearby.
- For a question about two releases, answer for each release and say what differs.
- Write for a non-engineer: say "a signed-in user", not "authenticated principal". Short.

Return exactly:
{{"status": "answer|unknown|ask_human", "sub_questions": ["..."],
 "answer_line": "one or two sentences",
 "claims": [{{"text": "...", "evidence_ids": ["..."]}}], "conflict_note": "" ,
 "missing": [], "ab_question": "", "confidence_hint": "low|medium|high"}}"""


def live_from_missing(specs: Any, missing: Any) -> list[Any]:
    """A later live route runs on a goal built from the planner's `missing` list, not on whatever
    query it wrote, so the extra investigation targets what is still unknown. No missing items
    means no second investigation: the live spec is dropped."""
    goal = "; ".join(str(m).strip() for m in (missing if isinstance(missing, list) else []) if m)
    out: list[Any] = []
    for s in specs if isinstance(specs, list) else []:
        if isinstance(s, dict) and s.get("route") == "live":
            if not goal:
                continue
            s = {**s, "query": f"Find out, trying each step: {goal}"[:700]}
        out.append(s)
    return out


# ---------------------------------------------------------------- evidence packing --------------
def _fact_ids(h: Hit) -> list[str]:
    return [e["source_id"] for e in h.meta.get("evidence", [])] or [h.source_id]


def hit_key(h: Hit) -> tuple[str, str, str]:
    return (h.kind, str(h.meta.get("fact_id") or h.meta.get("probe_id") or h.source_id), h.release)


def to_items(hits: list[Hit]) -> list[Item]:
    items: list[Item] = []
    for h in hits:
        if h.kind == "fact":
            c = h.meta.get("conflict")
            tail = f" | conf {h.confidence:.2f} | {h.meta.get('status')}"
            if c:
                tail += f" | CONFLICT({c['rule']}): {c['note'][:300]}"
            txt = f"FACT ({h.release}) {h.text}{tail}"
            items.append(Item(txt, "fact", _fact_ids(h), h.confidence))
        elif h.kind == "probe":
            txt = f"NOT FOUND ({h.release}) {h.text}" if h.meta.get("result") == "not_found" else (
                f"PROBE ({h.release}) {h.text}"
            )  # fmt: skip
            items.append(Item(txt, "fact", [h.source_id], 0.9))
        elif h.kind == "procedure":
            items.append(Item(f"PROCEDURE ({h.release}) {h.text}", "procedure", [h.source_id],
                              h.confidence))  # fmt: skip
        else:
            items.append(Item(f"{h.kind.upper()} ({h.release}) {h.text}", "evidence",
                              [h.source_id], h.confidence))  # fmt: skip
    return items


# ---------------------------------------------------------------- validation --------------------
@dataclass
class Answer:
    qid: str
    question: str
    releases: list[str]
    status: str
    answer_line: str
    claims: list[dict[str, Any]]
    conflict_note: str = ""
    missing: list[str] = field(default_factory=list)
    ab_question: str = ""
    confidence: float = 0.0
    confidence_hint: str = ""
    absent_probe_ids: list[str] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    rewritten_sentences: int = 0
    rendered: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    retrieved_ids: list[str] = field(default_factory=list)
    served_facts: list[dict[str, Any]] = field(default_factory=list)
    rounds: int = 0
    calls: int = 0
    cached_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    wall_s: float = 0.0
    config: str = "full"
    repeat: int = 0

    @property
    def behaviour(self) -> str:
        if self.status == "answer" and self.conflict_note:
            return "answer_with_conflict"
        return self.status

    def to_json(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["behaviour"] = self.behaviour
        return _mask_obj(d)  # type: ignore[no-any-return]


@dataclass
class Ctx:
    """What validation needs to know about one run."""

    releases: list[str]
    shown_ids: set[str]
    id_release: Callable[[str], str | None]
    conf: dict[str, float]
    hits: list[Hit]
    question: str

    def check_id(self, i: str) -> str | None:
        rel = self.id_release(i)
        if rel is None:
            return "not_in_db"
        if rel not in self.releases:
            return "wrong_release"
        if i not in self.shown_ids:
            return "not_in_context"
        return None

    def conf_of(self, i: str) -> float:
        return max(self.conf.get(i, 0.0), base_conf(i))

    def equal_rank_ids(self) -> set[str]:
        out: set[str] = set()
        for h in self.hits:
            c = h.meta.get("conflict")
            if c and c.get("equal_rank"):
                out.update(_fact_ids(h))
        return out

    def conflict_notes(self, ids: set[str]) -> list[str]:
        notes: list[str] = []
        for h in self.hits:
            c = h.meta.get("conflict")
            if c and ids & set(_fact_ids(h)) and c["note"] not in notes:
                notes.append(c["note"])
        return notes

    def absent_probes(self, min_overlap: int = 3) -> list[str]:
        if len(set(terms(self.question))) < min_overlap:
            return []
        return [
            h.source_id
            for h in self.hits
            if h.kind == "probe"
            and h.meta.get("result") == "not_found"
            and h.meta.get("overlap", 0) >= min_overlap
        ]


def _best_rank(ids: list[str]) -> int:
    ranks = [-1 if i.startswith("probe:") else RANK_DOES.index(source_type(i)) for i in ids]
    return min(ranks) if ranks else 9


def _content_words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) >= 4}


def _sentences(s: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+", s.strip()) if p.strip()]


def validate(raw: dict[str, Any], ctx: Ctx) -> dict[str, Any]:
    """Deterministic checks on the model's answer. Returns the fields of the final Answer."""
    rejected: list[dict[str, Any]] = []
    status = raw.get("status") if raw.get("status") in ANSWER_STATUSES else "unknown"
    missing = [str(m) for m in (raw.get("missing") or [])][:5]
    claims: list[dict[str, Any]] = []
    for c in raw.get("claims") or []:
        if not isinstance(c, dict):
            continue
        text = str(c.get("text", "")).strip()
        ids = [str(i) for i in (c.get("evidence_ids") or [])]
        if not text:
            continue
        good = []
        for i in ids:
            why = ctx.check_id(i)
            if why:
                rejected.append({"claim": text[:160], "id": i, "reason": why})
            else:
                good.append(i)
        if not good:
            rejected.append({"claim": text[:160], "reason": "no_valid_evidence_id"})
            continue
        conf = max(ctx.conf_of(i) for i in good)
        if conf < MIN_CLAIM_CONF:
            rejected.append({"claim": text[:160], "ids": good, "reason": f"confidence_{conf:.2f}"})
            continue
        claims.append({"text": text, "evidence_ids": good[:MAX_IDS_PER_CLAIM],
                       "confidence": round(conf, 2)})  # fmt: skip
    subs = [s for s in (raw.get("sub_questions") or []) if isinstance(s, str) and s.strip()]
    claims = claims[: MAX_CLAIMS_MULTI if len(subs) >= MULTI_PART else MAX_CLAIMS]

    note = str(raw.get("conflict_note") or "").strip()
    ab = str(raw.get("ab_question") or "").strip()
    cited = {i for c in claims for i in c["evidence_ids"]}

    # an equal-rank conflict the answer leans on is never settled by picking a side
    forced = bool(cited & ctx.equal_rank_ids())
    if forced:
        status = "ask_human"
    elif status == "ask_human":
        ranks = [_best_rank(c["evidence_ids"]) for c in claims]
        same = len(ranks) >= 2 and len(set(ranks)) < len(ranks)
        if not (ab and same):
            rejected.append({"reason": "ask_human_without_equal_rank_pair"})
            status = "answer" if claims else "unknown"
    if status == "ask_human" and not ab:
        notes = ctx.conflict_notes(cited)
        ab = "Which of the two conflicting sources is right? " + (notes[0] if notes else note)
    if status == "answer" and not claims:
        status = "unknown"
        missing = missing or ["no claim had a usable evidence id with confidence >= 0.6"]
    if status in ("answer", "ask_human") and not note:
        auto = ctx.conflict_notes(cited)
        note = " ".join(auto)[:500] if auto else ""

    absent = [i for c in claims for i in c["evidence_ids"] if i.startswith("probe:")]
    if status == "unknown":
        absent = absent or ctx.absent_probes()
        # claims that are not absence claims have no business in an unknown answer
        claims = [c for c in claims if all(i.startswith("probe:") for i in c["evidence_ids"])]
        if absent and not claims:
            claims = [{"text": "I looked for this in the running app and it is not there.",
                       "evidence_ids": absent[:2], "confidence": 0.95}]  # fmt: skip

    line, rewritten = _answer_line(str(raw.get("answer_line") or ""), claims, status)
    conf = min((c["confidence"] for c in claims), default=0.0)
    return {
        "status": status, "answer_line": line, "claims": claims, "conflict_note": note,
        "missing": missing, "ab_question": ab, "confidence": conf,
        "confidence_hint": str(raw.get("confidence_hint") or ""),
        "absent_probe_ids": sorted(set(absent)), "rejected": rejected,
        "rewritten_sentences": rewritten,
    }  # fmt: skip


def _answer_line(line: str, claims: list[dict[str, Any]], status: str) -> tuple[str, int]:
    """Keep only sentences some surviving claim backs; the rest become 'unknown'."""
    if status == "unknown":
        # an unknown answer explains what is missing; its sentences are not factual claims
        return (line or "unknown").strip(), 0
    claim_words = [_content_words(c["text"]) for c in claims]
    out: list[str] = []
    bad = 0
    for s in _sentences(line):
        w = _content_words(s)
        ok = len(w) <= 3 or any(len(w & cw) / len(w) >= 0.4 for cw in claim_words)
        if ok:
            out.append(s)
        else:
            bad += 1  # dropped, not replaced: a stray "unknown." read as part of the answer
    if not out:
        return (claims[0]["text"] if claims else "unknown."), bad
    return " ".join(out), bad


# ---------------------------------------------------------------- the agent ---------------------
class Agent:
    def __init__(
        self,
        retriever: Retriever,
        llm_fn: LLMFn,
        config: Config | None = None,
        trace_dir: Path | None = None,
    ) -> None:
        self.r = retriever
        self.llm_fn = llm_fn
        self.cfg = config or Config()
        self.trace_dir = trace_dir
        self._steps: list[dict[str, Any]] = []
        self._qid = "adhoc"
        self._t0 = 0.0
        self._pool_rel: dict[str, str] = {}

    # trace -------------------------------------------------------------------------------
    def _trace(self, step: str, **kw: Any) -> None:
        rec = {"step": step, "t": round(time.time() - self._t0, 2), **_mask_obj(kw)}
        self._steps.append(rec)
        if self.trace_dir:
            self.trace_dir.mkdir(parents=True, exist_ok=True)
            with (self.trace_dir / f"{self._qid}.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")

    def _call(self, prompt: str, system: str, role: str, acc: dict[str, Any]) -> str:
        t = time.time()
        res = self.llm_fn(prompt, system)
        out = res if isinstance(res, LLMOut) else LLMOut(str(res))
        acc["calls"] += 1
        acc["cached"] += int(out.cached)
        acc["tin"] += out.tokens_in
        acc["tout"] += out.tokens_out
        self._trace("llm", role=role, wall_s=round(out.wall_s or time.time() - t, 2),
                    cached=out.cached, tokens_in=out.tokens_in, tokens_out=out.tokens_out)  # fmt: skip
        return out.text

    def _live_available(self) -> bool:
        return not isinstance(self.r.investigator, NotAvailable)

    def _allowed(self) -> tuple[list[str], dict[str, str]]:
        dis = disabled_routes(self.cfg, self._live_available())
        return [r for r in ROUTES if r not in dis], dis

    # db helpers --------------------------------------------------------------------------
    def _id_release(self, i: str) -> str | None:
        if i.startswith("probe:"):
            row = self.r.con.execute(
                "SELECT release FROM probe WHERE id = ?", (i.split(":", 1)[1],)
            ).fetchone()
            return row[0] if row else None
        row = self.r.con.execute(
            "SELECT json_extract(attrs, '$.release') FROM node WHERE id = ? AND type = 'Source'",
            (i,),
        ).fetchone()
        if row:
            return str(row[0])
        # a query-time observation lives only in this run's pool until M5 stores it
        return self._pool_rel.get(i)

    def _cards(self, ids: list[str], hits: list[Hit]) -> dict[str, dict[str, str]]:
        spans: dict[str, str] = {}
        texts: dict[str, str] = {}
        for h in hits:
            if h.kind == "fact":
                for e in h.meta.get("evidence", []):
                    spans.setdefault(e["source_id"], e["span"])
            else:
                texts.setdefault(h.source_id, h.text)
        cards: dict[str, dict[str, str]] = {}
        for i in ids:
            if i.startswith("probe:"):
                row = self.r.con.execute(
                    "SELECT question_sig, release, result FROM probe WHERE id = ?",
                    (i.split(":", 1)[1],),
                ).fetchone()
                sig, rel, res = row if row else ("", "", "")
                cards[i] = {"type": "probe", "location": f"probe {i.split(':', 1)[1]}",
                            "release": rel, "quote": f"{sig} -> {res}"}  # fmt: skip
                continue
            row = self.r.con.execute("SELECT name, attrs FROM node WHERE id = ?", (i,)).fetchone()
            name, attrs = (row[0], json.loads(row[1])) if row else ("", {})
            loc = attrs.get("path") or name
            if attrs.get("kind") == "code":
                loc = f"{attrs.get('path')}:{attrs.get('line')} {attrs.get('symbol', '')}".strip()
            elif attrs.get("kind") in ("ui", "live_observation"):
                loc = name
            quote = spans.get(i) or texts.get(i) or ""
            cards[i] = {"type": source_type(i), "location": str(loc),
                        "release": str(attrs.get("release", "")), "quote": quote}  # fmt: skip
        return cards

    # the loop ----------------------------------------------------------------------------
    def run(
        self, question: str, releases: list[str], qid: str = "adhoc", repeat: int = 0
    ) -> Answer:
        from brain.render import render

        self._steps, self._qid, self._t0 = [], qid, time.time()
        self.r.live_calls, self.r.live_hints, self.r.investigations = 0, [], []
        if self.trace_dir and (self.trace_dir / f"{qid}.jsonl").exists():
            (self.trace_dir / f"{qid}.jsonl").unlink()  # one trace file per run of a question
        acc = {"calls": 0, "cached": 0, "tin": 0, "tout": 0}
        hints = preclassify(question)
        allowed, disabled = self._allowed()
        self._trace("pre", question=question, releases=releases, hints=hints,
                    allowed=allowed, disabled=disabled, config=self.cfg.name)  # fmt: skip
        hits: dict[tuple[str, str, str], Hit] = {}
        ran: set[tuple[str, str]] = set()
        history: list[dict[str, Any]] = []
        rounds = 0
        for rnd in range(1, self.cfg.max_rounds + 1):
            view = ""
            if rnd > 1:
                view = self._planner_view(list(hits.values()))
            live_left = LIVE_PER_QUESTION - self.r.live_calls
            # a refused live call only burns a round, so the route is dropped once it is used up
            usable = allowed if live_left > 0 else [r for r in allowed if r != "live"]
            prompt = planner_prompt(question, releases, hints, allowed, disabled, rnd,
                                    self.cfg.max_rounds, view, history, live_left)  # fmt: skip
            plan = parse_json(self._call(prompt, PLANNER_SYSTEM, f"planner{rnd}", acc))
            if plan is None:
                self._trace("plan_unparseable", round=rnd)
                plan = {"routes": self._default_routes(question, allowed)} if rnd == 1 else {
                    "have_enough": True
                }  # fmt: skip
            specs = (
                plan.get("routes") if rnd == 1 else (plan.get("next_routes") or plan.get("routes"))
            )
            done = bool(plan.get("have_enough")) and rnd > 1
            decision = {"round": rnd, "have_enough": done, "missing": plan.get("missing", []),
                        "routes": specs or []}  # fmt: skip
            history.append(decision)
            self._trace("plan", **decision)
            if done:
                break
            if rnd > 1:
                specs = live_from_missing(specs, plan.get("missing"))
            todo = self._clean_specs(specs, usable, ran)
            if rnd == 1 and not todo:
                todo = self._clean_specs(self._default_routes(question, allowed), allowed, ran)
            if rnd == 1 and "text" in allowed:
                # dev runs showed the planner favouring code and docs queries and skipping the
                # crawl request observations, which are the best stored evidence; look there once
                auto = {"route": "text", "kinds": ["ui"], "why": "auto",
                        "query": " ".join(terms(question, 10))}  # fmt: skip
                todo += self._clean_specs([auto], allowed, ran)
            if rnd == 1 and "image" in allowed and is_procedure(question):
                img = {"route": "image", "why": "auto", "query": " ".join(terms(question, 10))}
                todo += self._clean_specs([img], allowed, ran) if not any(
                    s.get("route") == "image" for s in todo
                ) else []  # fmt: skip
            if rnd == 1:  # round 1 spends at most one live call, the other is for `missing`
                lives = [s for s in todo if s.get("route") == "live"]
                todo = [s for s in todo if s.get("route") != "live"] + lives[:1]
            if not todo:
                break
            rounds = rnd
            todo.sort(key=lambda s: s.get("route") == "live")  # live last, so it sees the hints
            for spec in todo:
                if spec.get("route") == "live":
                    self.r.live_hints = endpoint_hints(list(hits.values()))
                res = self.r.run(spec, releases)
                new = 0
                for h in res.hits:
                    k = hit_key(h)
                    if k not in hits:
                        hits[k] = h
                        new += 1
                self._trace("retrieve", round=rnd, spec=spec, n_hits=len(res.hits), new=new,
                            error=res.error, ids=[h.source_id for h in res.hits][:30])  # fmt: skip

        all_hits = list(hits.values())
        packed = pack(to_items(all_hits), self.cfg.budget, label=f"answer:{qid}")
        self._trace("pack", tokens=packed.tokens, kept=len(packed.kept), dropped=packed.dropped)
        raw = parse_json(
            self._call(
                answer_prompt(question, releases, hints, packed), ANSWER_SYSTEM, "answer", acc
            )
        )
        if raw is None:
            self._trace("answer_unparseable")
            raw = {"status": "unknown", "missing": ["the model returned no valid JSON"]}
        self._trace("answer_raw", raw=raw)
        shown = {i for it in packed.kept for i in it.source_ids}
        conf: dict[str, float] = {}
        for h in all_hits:
            if h.kind == "fact":
                for i in _fact_ids(h):
                    conf[i] = max(conf.get(i, 0.0), h.confidence)
        self._pool_rel = {h.source_id: h.release for h in all_hits if h.kind == "live_observation"}
        ctx = Ctx(releases, shown, self._id_release, conf, all_hits, question)
        final = validate(raw, ctx)
        ids = list(dict.fromkeys(i for c in final["claims"] for i in c["evidence_ids"]))
        ans = Answer(
            qid=qid, question=question, releases=releases, evidence_ids=ids,
            retrieved_ids=sorted({i for h in all_hits for i in
                                  (_fact_ids(h) if h.kind == "fact" else [h.source_id])}),
            served_facts=[{"fact_id": h.meta["fact_id"], "release": h.release,
                           "valid_from": h.meta["valid_from"], "valid_to": h.meta["valid_to"]}
                          for h in all_hits if h.kind == "fact"],
            rounds=rounds, calls=acc["calls"], cached_calls=acc["cached"],
            tokens_in=acc["tin"], tokens_out=acc["tout"], config=self.cfg.name, repeat=repeat,
            **final,
        )  # fmt: skip
        ans.rendered = render(ans, self._cards(ids, all_hits))
        ans.wall_s = round(time.time() - self._t0, 2)
        self._trace("end", status=ans.status, behaviour=ans.behaviour, rejected=ans.rejected,
                    wall_s=ans.wall_s, calls=ans.calls, tokens_in=ans.tokens_in,
                    tokens_out=ans.tokens_out)  # fmt: skip
        return ans

    def _planner_view(self, hits: list[Hit]) -> str:
        items = [
            Item(f"{h.release} | {h.kind} | {h.confidence:.2f} | {h.text[:140]}".replace("\n", " "),
                 "fact" if h.kind in ("fact", "probe") else "evidence",
                 _fact_ids(h)[:2] if h.kind == "fact" else [h.source_id], h.confidence)
            for h in hits
        ]  # fmt: skip
        return pack(items, PLANNER_VIEW_BUDGET, label="planner").text

    def _clean_specs(
        self, specs: Any, allowed: list[str], ran: set[tuple[str, str]]
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for s in specs if isinstance(specs, list) else []:
            if not isinstance(s, dict) or s.get("route") not in allowed:
                continue
            key = (s["route"], str(s.get("query", "")).strip().lower())
            if not key[1] or key in ran:
                continue
            ran.add(key)
            out.append(s)
        return out[:MAX_ROUTES_PER_ROUND]

    @staticmethod
    def _default_routes(question: str, allowed: list[str]) -> list[dict[str, Any]]:
        q = " ".join(terms(question, 10))
        return [
            {"route": r, "query": q, "why": "default"} for r in ("graph", "text") if r in allowed
        ]


def build_agent(
    config: Config, *, db_path: str | Path | None = None, llm_fn: LLMFn | None = None,
    trace_dir: Path | None = None, repeat: int = 0, investigator: Any = None,
) -> Agent:  # fmt: skip
    if investigator is None and not config.no_live:
        from brain.live.investigator import LiveInvestigator

        investigator = LiveInvestigator()
    r = Retriever(db_path or db.DEFAULT_DB, memory=not config.no_memory, investigator=investigator)
    return Agent(r, llm_fn or default_llm(config.model, repeat), config, trace_dir)


def releases_for_scope(scope: str) -> list[str]:
    return [p.strip() for p in re.split(r"->|,", scope) if p.strip()]
