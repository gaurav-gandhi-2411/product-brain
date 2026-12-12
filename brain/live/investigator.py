from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
import time
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Any, Protocol

from brain import llm
from brain.db import add_source
from brain.live import sandbox as sbx
from brain.live.records import now_iso
from brain.redact import mask

NOT_BUILT = "live investigator not built"
MODEL = "sonnet"
STEP_TIMEOUT_S = 120  # kills the model subprocess; tools carry their own playwright timeouts
CONFIDENCE = 0.95  # D4: a query-time look at the running app
TOOLS = ("http", "browser")

SYSTEM = (
    "You operate one throwaway instance of a web app through two tools and report what it "
    "does. You know nothing about this product beyond the goal, the hints and the tool results "
    "shown to you: never use prior knowledge of it, never guess paths that no hint or result "
    "supports. Reply with one JSON object only."
)


class Investigator(Protocol):
    """What the retrieval layer needs from a live run.

    Returns {"observations": [{"source_id", "text", "release"?, "confidence"?}], "error": str|None}.
    Each source_id is `live:<REL>:<run>:<n>`; retrieval stores them as kind live_observation.
    The build-time crawl is type ui and never goes through here.
    `mode` is "read" for a lookup against a running instance or "act" for a state-changing probe.
    """

    def __call__(
        self, goal: str, role: str, release: str, mode: str, hints: list[str] | None = None
    ) -> dict[str, Any]: ...


class NotAvailable:
    """Stand-in for runs without a live route, so the agent gets a clean miss."""

    def __call__(
        self, goal: str, role: str, release: str, mode: str, hints: list[str] | None = None
    ) -> dict[str, Any]:
        return {"observations": [], "error": NOT_BUILT}


@dataclass
class Investigation:
    goal: str
    role: str
    release: str
    mode: str
    run_id: str
    observations: list[dict[str, Any]] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)
    confidence: Any = None
    signature: str = ""
    steps: list[dict[str, Any]] = field(default_factory=list)
    stop: str = ""  # done | max_steps | error
    error: str | None = None
    stats: dict[str, Any] = field(default_factory=dict)


# ---- trace templating ------------------------------------------------------------------------
_QUOTED = re.compile(r"(?<!\w)(\"[^\"]*\"|'[^']*')(?!\w)")
_IDS = re.compile(r"\b(memos|shares|attachments|comments)/([A-Za-z0-9_-]{6,})")
_UID = re.compile(r'"(uid|[A-Za-z]*[tT]oken)"\s*:\s*"([^"]{6,})"')


def normalise_goal(goal: str) -> str:
    g = _QUOTED.sub("<str>", goal.lower())
    return re.sub(r"\d+", "<n>", re.sub(r"\s+", " ", g)).strip()


def signature(release: str, mode: str, role: str, goal: str) -> str:
    raw = "|".join([release, mode, role, normalise_goal(goal)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class Templater:
    """Turns values the run saw in earlier results into named placeholders in later args."""

    def __init__(self) -> None:
        self.names: dict[str, str] = {}
        self._count: dict[str, int] = {}

    def learn(self, text: str) -> None:
        found = [(m.group(1).rstrip("s"), m.group(2)) for m in _IDS.finditer(text)]
        found += [("token" if "oken" in m.group(1) else "uid", m.group(2))
                  for m in _UID.finditer(text)]  # fmt: skip
        for kind, val in found:
            if val not in self.names:
                self._count[kind] = self._count.get(kind, 0) + 1
                self.names[val] = f"{{{kind}_{self._count[kind]}}}"

    def apply(self, o: Any) -> Any:
        if isinstance(o, str):
            for val in sorted(self.names, key=len, reverse=True):
                o = o.replace(val, self.names[val])
            return o
        if isinstance(o, list):
            return [self.apply(x) for x in o]
        if isinstance(o, dict):
            return {k: self.apply(v) for k, v in o.items()}
        return o


# ---- prompt and parsing ----------------------------------------------------------------------
def _clip(s: Any, n: int) -> str:
    t = re.sub(r"\s+", " ", str(s)).strip()
    return t if len(t) <= n else t[: n - 3] + "..."


def build_prompt(
    goal: str, role: str, release: str, mode: str, hints: list[str], history: list[dict[str, Any]],
    step: int, max_steps: int,
) -> str:  # fmt: skip
    lines = [
        f"Goal: {goal}",
        (
            f"Primary role in the question: {role}. Actors you may use: {list(sbx.ACTORS)} "
            "(guest is not signed in; the others carry their own session). Use other actors "
            "when the goal needs them."
        ),
        "Tools:",
        (
            '- http: {"tool":"http","args":{"actor":str,"method":"GET|POST|PUT|PATCH|DELETE",'
            '"path":"/...","json":object|null,"query":object|null}}'
        ),
        (
            '- browser: {"tool":"browser","args":{"actor":str,"route":"/..."}} opens the page '
            "and returns title, visible text and a screenshot id."
        ),
        (
            "Paths are relative to the instance. Anything outside it is refused. The instance "
            "is disposable and starts with only these users and no content; create what you "
            "need."
        ),
        "Hints from the caller's own evidence (paths, routes, rules; may be incomplete):",
        *([f"- {h}" for h in hints] or ["- none"]),
        "Previous steps:",
        *([json.dumps(h) for h in history] or ["- none yet"]),
        (
            f"This is step {step} of at most {max_steps}. Be economical, stop as soon as the "
            "goal is answered. Reply with exactly one JSON object, either"
        ),
        '{"thought_short":str,"action":{"tool":...,"args":{...}}}',
        "or, when done,",
        '{"thought_short":str,"action":{"done":true,"findings":[str],"confidence":"low|medium|high"}}',
        "Findings must only state what the tool results showed, with status codes.",
    ]  # fmt: skip
    return "\n".join(lines)


def parse_step(text: str) -> dict[str, Any] | None:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        v = json.loads(t[a : b + 1])
    except json.JSONDecodeError:
        return None
    return v if isinstance(v, dict) else None


def _timed_runner(argv: list[str], stdin_text: str) -> tuple[int, str, str]:
    p = subprocess.run(argv, check=False, input=stdin_text, capture_output=True, text=True,
                       encoding="utf-8", timeout=STEP_TIMEOUT_S)  # fmt: skip
    return p.returncode, p.stdout, p.stderr


LLMFn = Callable[[str, str], tuple[str, dict[str, Any]]]


def default_llm() -> LLMFn:
    def run(prompt: str, system: str) -> tuple[str, dict[str, Any]]:
        text = llm.call(MODEL, prompt, system=system, json_mode=True, runner=_timed_runner)
        return text, llm.last_call()

    return run


def validate_action(action: Any) -> dict[str, Any]:
    """Raise GuardError for anything the loop must not execute."""
    from brain.live.tools import METHODS, GuardError, check_actor, check_path

    if not isinstance(action, dict) or action.get("tool") not in TOOLS:
        raise GuardError(f"tool must be one of {list(TOOLS)}")
    args = action.get("args")
    if not isinstance(args, dict):
        raise GuardError("args must be an object")
    check_actor(args.get("actor"))
    if action["tool"] == "http":
        if str(args.get("method", "")).upper() not in METHODS:
            raise GuardError(f"method must be one of {list(METHODS)}")
        check_path(args.get("path"))
    else:
        check_path(args.get("route"))
    return args


def _render(o: dict[str, Any]) -> str:
    req = o["request"]
    head = f"live probe {o['release']} {o['mode']}: as {o['actor']} "
    if o["tool"] == "http":
        body = f" json {json.dumps(req['json'])}" if req.get("json") is not None else ""
        q = f" query {json.dumps(req['query'])}" if req.get("query") else ""
        return mask(f"{head}{req['method']} {req['path']}{q}{body} -> {o['status']}; "
                    f"body: {o['body_excerpt']}")  # fmt: skip
    return mask(f"{head}opened {req['route']} -> {o['status']}; title: {o['title']}; "
                f"text: {o['dom_text']}")  # fmt: skip


def investigate(
    goal: str,
    role: str,
    release: str,
    mode: str = "pub",
    hints: list[str] | None = None,
    run_id: str | None = None,
    max_steps: int = 8,
    *,
    llm_fn: LLMFn | None = None,
    sandbox_session: Callable[[str, str, str], AbstractContextManager[Any]] | None = None,
    tools_factory: Callable[[Any], Any] | None = None,
) -> Investigation:
    """Run one investigation in a fresh sandbox. Nothing is written to brain.db here."""
    from brain.live.tools import GuardError, Tools

    run_id = run_id or uuid.uuid4().hex[:6]
    hints = [mask(h) for h in (hints or [])][:10]
    llm_fn = llm_fn or default_llm()
    inv = Investigation(goal, role, release, mode, run_id,
                        signature=signature(release, mode, role, goal))  # fmt: skip
    stats: dict[str, Any] = {"llm_calls": 0, "cache_hits": 0, "step_s": [], "llm_s": [],
                             "screenshots": 0, "sandbox_start_s": 0.0, "sandbox_seed_s": 0.0}  # fmt: skip
    inv.stats = stats
    t_all = time.time()
    tpl = Templater()
    history: list[dict[str, Any]] = []
    make = sandbox_session or sbx.session
    try:
        with make(release, mode, run_id) as sb:
            stats["sandbox_start_s"] = getattr(sb, "start_s", 0.0)
            stats["sandbox_seed_s"] = getattr(sb, "seed_s", 0.0)
            tools = (tools_factory or Tools)(sb)
            try:
                for step in range(1, max_steps + 1):
                    t_step = time.time()
                    prompt = build_prompt(goal, role, release, mode, hints, history, step,
                                          max_steps)  # fmt: skip
                    try:
                        text, st = llm_fn(prompt, SYSTEM)
                    except subprocess.TimeoutExpired:
                        inv.stop, inv.error = "error", f"model step timed out ({STEP_TIMEOUT_S}s)"
                        break
                    except llm.LLMError as e:
                        inv.stop, inv.error = "error", f"model call failed: {str(e)[:200]}"
                        break
                    stats["llm_calls"] += 1
                    stats["cache_hits"] += 1 if st.get("cached") else 0
                    stats["llm_s"].append(round(float(st.get("wall_s", 0.0)), 2))
                    msg = parse_step(text)
                    action = (msg or {}).get("action")
                    if isinstance(action, dict) and action.get("done"):
                        f = action.get("findings")
                        inv.findings = [mask(str(x)) for x in f] if isinstance(f, list) else []
                        inv.confidence = action.get("confidence")
                        inv.stop = "done"
                        stats["step_s"].append(round(time.time() - t_step, 2))
                        break
                    note = {
                        "step": step,
                        "thought": _clip((msg or {}).get("thought_short", ""), 200),
                    }
                    try:
                        if msg is None:
                            raise GuardError("reply was not a JSON object")
                        args = validate_action(action)
                        n = len(inv.observations) + 1
                        shot = (
                            f"shot:{release}:{run_id}:{n}" if action["tool"] == "browser" else None
                        )
                        res = (tools.http(args["actor"], str(args["method"]).upper(), args["path"],
                                          json=args.get("json"), query=args.get("query"))
                               if action["tool"] == "http" else
                               tools.browser(args["actor"], args["route"], shot_id=shot))  # fmt: skip
                    except GuardError as e:
                        note["refused"] = str(e)
                    except Exception as e:  # noqa: BLE001  a failed tool call is a result, not a crash
                        note["tool_error"] = _clip(f"{type(e).__name__}: {e}", 200)
                        inv.error = inv.error or note["tool_error"]
                    else:
                        obs = _observation(release, mode, run_id, n, action["tool"], args, res)
                        inv.observations.append(obs)
                        stats["screenshots"] += 1 if obs["screenshot_id"] else 0
                        inv.steps.append({
                            "tool": action["tool"], "args_template": tpl.apply(args),
                            "expects_status": res.get("status", 200),
                        })  # fmt: skip
                        tpl.learn(res.get("raw") or res.get("dom_text", ""))
                        note["action"] = {"tool": action["tool"], "args": args}
                        note["result"] = {k: obs[k] for k in ("status", "body_excerpt", "dom_text",
                                                              "title") if k in obs}  # fmt: skip
                        note["result"]["status"] = obs["status"]
                    note["result"] = _shrink_result(note.get("result"))
                    history.append(note)
                    stats["step_s"].append(round(time.time() - t_step, 2))
                else:
                    inv.stop = "max_steps"
            finally:
                tools.close()
    except Exception as e:  # noqa: BLE001  docker or seed trouble is reported, not raised
        inv.stop, inv.error = "error", mask(f"{type(e).__name__}: {e}")[:300]
    stats["total_s"] = round(time.time() - t_all, 2)
    return inv


def _shrink_result(r: Any) -> Any:
    if not isinstance(r, dict):
        return r
    return {k: (_clip(v, 450) if isinstance(v, str) else v) for k, v in r.items()}


def _observation(
    release: str, mode: str, run_id: str, n: int, tool: str, args: dict[str, Any], res: dict[str, Any]
) -> dict[str, Any]:  # fmt: skip
    o: dict[str, Any] = {
        "id": f"live:{release}:{run_id}:{n}", "release": release, "mode": mode,
        "actor": args["actor"], "tool": tool, "status": res.get("status"),
        "screenshot_id": res.get("screenshot_id"), "at": now_iso(),
    }  # fmt: skip
    if tool == "http":
        o["request"] = {"method": str(args["method"]).upper(), "path": args["path"],
                        "json": args.get("json"), "query": args.get("query")}  # fmt: skip
        o["body_excerpt"] = res.get("body_excerpt", "")
        if res.get("headers") and res["headers"] != "{}":
            o["headers"] = res["headers"]
    else:
        o["request"] = {"route": args["route"]}
        o["title"], o["dom_text"] = res.get("title", ""), res.get("dom_text", "")
        o["final_path"] = res.get("final_path")
    return o


def persist(con: sqlite3.Connection, run_id: str, inv: Investigation) -> list[str]:
    """Store observations as live_observation sources. Opt-in: used by learning, not by ask."""
    ids: list[str] = []
    for o in inv.observations:
        con.execute("DELETE FROM text_fts WHERE source_id = ?", (o["id"],))
        req = o["request"]
        what = f"{req['method']} {req['path']}" if o["tool"] == "http" else f"open {req['route']}"
        add_source(
            con, source_id=o["id"], release=o["release"], kind="live_observation",
            path=what, title=f"live {o['release']} {o['actor']} {what} -> {o['status']}",
            text=_render(o),
            attrs={"mode": o["mode"], "actor": o["actor"], "run_id": run_id,
                   "screenshot_id": o["screenshot_id"], "at": o["at"]},
        )  # fmt: skip
        ids.append(o["id"])
    con.commit()
    return ids


class LiveInvestigator:
    """The Protocol the retriever calls. One fresh sandbox per call; at most one per question
    release is the caller's budget, enforced in the retriever."""

    def __init__(self, sandbox_mode: str = "pub", max_steps: int = 8, **kw: Any) -> None:
        self.sandbox_mode, self.max_steps, self.kw = sandbox_mode, max_steps, kw
        self.last: Investigation | None = None

    def __call__(
        self, goal: str, role: str, release: str, mode: str, hints: list[str] | None = None
    ) -> dict[str, Any]:
        inv = investigate(goal, role, release, self.sandbox_mode, hints,
                          max_steps=self.max_steps, **self.kw)  # fmt: skip
        self.last = inv
        obs = [{"source_id": o["id"], "text": _render(o), "release": release,
                "confidence": CONFIDENCE} for o in inv.observations]  # fmt: skip
        err = inv.error if inv.stop == "error" else None
        return {"observations": obs, "error": err, "investigation": inv}
