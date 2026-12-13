from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from brain import db, llm
from brain.pack import BUDGET_TEST_AUTHOR, Item, Packed, pack
from brain.redact import mask
from brain.retrieve import Hit, Retriever

OUT_TESTS = db.ROOT / "out" / "tests"
TEST_NAME = "test_share_link_r2.py"
FAIL_CHARS = 3000
RUN_TIMEOUT_S = 420
LLMText = Callable[[str, str], str]

SYSTEM = "You write one small, correct pytest file. Reply with the python source only."

# The container start is fixed code, not model output: it is the part that must not vary.
FIXTURE = '''import pytest
from brain.live import sandbox


@pytest.fixture(scope="module")
def app():
    """A fresh container for the release under test; removed when the module is done."""
    sb = sandbox.acquire("{release}", "pub", "testgen")
    try:
        yield {{"base": sb.base, "tokens": dict(sb.tokens)}}  # tokens: admin, alice, bob, carol
    finally:
        sandbox.release_sandbox(sb)
'''

TASK = """Write a pytest file that tests this feature end to end against a running Memos {release}
container: "{feature}".
Scenario, in this order:
1. alice creates a memo (API, alice's bearer token).
2. alice creates a share link for it (API).
3. a guest (no token) opens the share URL through the API and gets the memo.
4. a guest opens the share URL in the browser and sees the memo text.
5. alice revokes the share link (API).
6. the guest then fetches the same share through the API and gets 404 (or the failure the
   context shows for a dead link); and the browser no longer shows the memo text.
Rules:
- Use ONLY endpoints, field names, status codes and UI labels that appear in the context below.
  If a detail is not in the context, derive it from the closest context line, do not invent.
- Use `from playwright.sync_api import sync_playwright` (sync API, headless chromium) and
  `requests`-free HTTP: use urllib or `from brain.live.api import call` (call(base, method, path,
  token=..., body=...) returns an object with .status, .text, .json()).
- Start the file with the fixture block below, copied verbatim (imports included), then the test.
- One test function, named test_share_link_lifecycle. Short comments only.
- Do not print or assert on secrets. Reply with the python source only, no markdown fence.

Fixture block:
{fixture}
Context from the brain (release {release}; ids in brackets):
{context}
"""

REPAIR = """Your test file failed when run. Fix it, using the failure output and the same context.
Keep the fixture block unchanged. Reply with the full corrected python source only.

Current file:
{code}

Failure output (trimmed, masked):
{failure}

Context from the brain (release {release}; ids in brackets):
{context}
"""

QUERIES = (
    "share link memo create revoke guest",
    "create memo POST api memos visibility",
    "share panel button copy link expire",
)


def _fact_item(h: Hit) -> Item:
    ids = [e["source_id"] for e in h.meta.get("evidence", [])][:2] or [h.source_id]
    return Item(f"FACT {h.text}", "fact", ids, h.confidence)


def build_context(feature: str, release: str, r: Retriever, budget: int = BUDGET_TEST_AUTHOR
                  ) -> Packed:  # fmt: skip
    """Facts valid at the release, plus ui, doc and code rows (endpoints, observed statuses,
    labels). The brain only; no repo access."""
    items: list[Item] = []
    for q in (feature, *QUERIES):
        for h in r.graph(q, [release], limit=8):
            if h.kind == "fact":
                items.append(_fact_item(h))
        for h in r.text(q, [release], kinds=["ui", "doc", "code"], limit=3):
            items.append(Item(f"{h.kind.upper()} {h.text}", "evidence", [h.source_id],
                              h.confidence + (0.5 if h.kind == "ui" else 0.0)))  # fmt: skip
    return pack(items, budget, label=f"testgen:{feature}")


def extract_code(text: str) -> str:
    """Model reply to source: drop a markdown fence if it added one."""
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    return (m.group(1) if m else text).strip() + "\n"


def trim_failure(out: str, limit: int = FAIL_CHARS) -> str:
    """Keep the tail (assertion and summary live there), masked."""
    s = mask(out)
    return s if len(s) <= limit else "...\n" + s[-limit:]


def run_pytest(path: Path) -> tuple[bool, str, float]:
    env = {**os.environ, "PYTHONPATH": str(db.ROOT)}
    t0 = time.time()
    try:
        p = subprocess.run(
            [sys.executable, "-m", "pytest", str(path), "-x", "-q", "--tb=short",
             "-p", "no:cacheprovider"],
            capture_output=True, text=True, encoding="utf-8", timeout=RUN_TIMEOUT_S,
            env=env, cwd=str(db.ROOT), check=False,
        )  # fmt: skip
        return p.returncode == 0, p.stdout + p.stderr, time.time() - t0
    except subprocess.TimeoutExpired as e:
        return False, f"timeout after {RUN_TIMEOUT_S}s\n{e.stdout or ''}", time.time() - t0


def generate(
    feature: str, release: str, ctx: Packed, llm_fn: LLMText, run: Callable[[Path], Any],
    out_dir: Path,
) -> dict[str, Any]:  # fmt: skip
    """One generation, one run, and if red one repair round and one more run."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / TEST_NAME
    fixture = FIXTURE.format(release=release)
    prompt = TASK.format(release=release, feature=feature, fixture=fixture, context=ctx.text)
    code = extract_code(llm_fn(prompt, SYSTEM))
    attempts: list[dict[str, Any]] = []
    for n in (1, 2):
        path.write_text(code, encoding="utf-8")
        ok, out, secs = run(path)
        attempts.append({"attempt": n, "passed": ok, "seconds": round(secs, 1),
                         "output_tail": "" if ok else trim_failure(out)})  # fmt: skip
        if ok or n == 2:
            break
        rp = REPAIR.format(code=code, failure=attempts[-1]["output_tail"], release=release,
                           context=ctx.text)  # fmt: skip
        code = extract_code(llm_fn(rp, SYSTEM))
    return {"path": str(path), "attempts": attempts, "passed": attempts[-1]["passed"]}


def render_run_md(feature: str, release: str, ctx: Packed, res: dict[str, Any], wall: float) -> str:
    ids = sorted({i for it in ctx.kept for i in it.source_ids})
    lines = [f"# testgen run: {feature} ({release})", "",
             (f"Context: {ctx.tokens} of {ctx.budget} estimated tokens, {len(ctx.kept)} items "
              f"kept, {len(ctx.dropped)} dropped. Brain only, no repo access."), "",
             "Context ids used:"]  # fmt: skip
    lines += [f"- {mask(i)}" for i in ids]
    lines += ["", "| attempt | result | seconds |", "|---|---|---|"]
    for a in res["attempts"]:
        lines.append(f"| {a['attempt']} | {'pass' if a['passed'] else 'fail'} | {a['seconds']} |")
    verdict = "GREEN" if res["passed"] else "RED"
    lines += ["", f"Final: {verdict}. Total wall {wall:.0f} s incl. model calls and containers."]
    if not res["passed"]:
        lines += ["", "Failure output of the last attempt (trimmed, masked):", "", "```",
                  res["attempts"][-1]["output_tail"], "```"]  # fmt: skip
    return "\n".join(lines) + "\n"


def run_testgen(feature: str, release: str = "R2", db_path: str | Path | None = None,
                llm_fn: LLMText | None = None, out_dir: Path | None = None) -> dict[str, Any]:
    out_dir = out_dir or OUT_TESTS
    fn = llm_fn or (lambda p, s: llm.call("sonnet", p, system=s))
    r = Retriever(db_path or db.DEFAULT_DB, memory=False)  # read-only
    ctx = build_context(feature, release, r)
    r.close()
    t0 = time.time()
    res = generate(feature, release, ctx, fn, run_pytest, out_dir)
    wall = time.time() - t0
    (out_dir / "RUN.md").write_text(render_run_md(feature, release, ctx, res, wall),
                                    encoding="utf-8")  # fmt: skip
    (out_dir / "context.txt").write_text(ctx.text, encoding="utf-8")
    print(mask(json.dumps({"passed": res["passed"], "attempts": [
        {k: a[k] for k in ("attempt", "passed", "seconds")} for a in res["attempts"]],
        "context_tokens": ctx.tokens, "wall_s": round(wall, 1)})))  # fmt: skip
    return res
