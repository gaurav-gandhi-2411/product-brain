from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from brain.db import ROOT

# the env overrides let a cost measurement run against an empty cache and its own log (D8)
CACHE_DIR = Path(os.environ.get("BRAIN_LLM_CACHE_DIR") or ROOT / ".cache" / "llm")
LOG_PATH = Path(os.environ.get("BRAIN_LLM_LOG") or ROOT / ".cache" / "llm_log.jsonl")
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:7b"
MAX_TRIES = 5

# A short system prompt and no tools: the default Claude Code prompt alone is ~45k tokens.
DEFAULT_SYSTEM = "You are a precise assistant. Answer only what is asked."

_sem = threading.BoundedSemaphore(3)
_log_lock = threading.Lock()

# runner(argv, stdin_text) -> (returncode, stdout, stderr)
Runner = Callable[[list[str], str], tuple[int, str, str]]


class LLMError(RuntimeError):
    pass


class UsageLimit(LLMError):
    """The subscription window is used up. Retrying inside the run is pointless."""


_CLEAN_CWD = tempfile.mkdtemp(prefix="brain_llm_")


def _subprocess_runner(argv: list[str], stdin_text: str) -> tuple[int, str, str]:
    p = subprocess.run(
        argv,
        check=False,
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
        cwd=_CLEAN_CWD,  # no project CLAUDE.md or settings discovery from the repo dir
    )
    return p.returncode, p.stdout, p.stderr


_tls = threading.local()


def _stats(cached: bool, wall: float, u: dict[str, Any]) -> dict[str, Any]:
    tin = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
           + u.get("cache_read_input_tokens", 0))  # fmt: skip
    return {"cached": cached, "wall_s": round(wall, 2), "tokens_in": tin,
            "tokens_out": u.get("output_tokens", 0) or 0}  # fmt: skip


def last_call() -> dict[str, Any]:
    """Stats of the calling thread's most recent call(). Lets the agent trace without a new API."""
    return dict(getattr(_tls, "last", {}))


def _key(model: str, system: str | None, prompt: str, json_mode: bool) -> str:
    parts: list[Any] = [model, system or "", prompt, json_mode]
    salt = os.environ.get("BRAIN_LLM_CACHE_SALT")
    if salt:  # a rerun that must draw fresh samples; unset keeps every existing key
        parts.append(salt)
    raw = json.dumps(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _log(rec: dict[str, Any]) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _log_lock, LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def _sleep_backoff(attempt: int) -> None:
    time.sleep(min(60.0, 2.0**attempt) * (0.5 + random.random()))


def _cached(key: str) -> dict[str, Any] | None:
    p = CACHE_DIR / f"{key}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _store(key: str, rec: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{key}.json").write_text(json.dumps(rec), encoding="utf-8")


def _with_retries(fn: Callable[[], Any], sleep: Callable[[int], None]) -> Any:
    last: Exception | None = None
    for attempt in range(MAX_TRIES):
        try:
            return fn()
        except UsageLimit:
            raise  # waiting a few seconds cannot lift a 5-hour window
        except LLMError as e:
            last = e
            if attempt < MAX_TRIES - 1:
                sleep(attempt)
    raise LLMError(f"gave up after {MAX_TRIES} tries: {last}")


def call(
    model: str,
    prompt: str,
    *,
    system: str | None = None,
    json_mode: bool = False,
    runner: Runner | None = None,
    sleep: Callable[[int], None] = _sleep_backoff,
) -> str:
    """Run `claude -p` headless. Subscription auth only, no API key env var."""
    key = _key(model, system, prompt, json_mode)
    sig = key[:12]
    hit = _cached(key)
    if hit is not None:
        _log({"ts": time.time(), "model": model, "cached": True, "wall_s": 0.0, "prompt_sig": sig})
        _tls.last = _stats(True, 0.0, hit.get("usage") or {})
        return hit["text"]
    sys_prompt = system or DEFAULT_SYSTEM
    if json_mode:
        sys_prompt += " Reply with a single valid JSON value and nothing else."
    argv = [
        "claude", "-p", "--model", model, "--output-format", "json",
        "--no-session-persistence", "--tools", "", "--system-prompt", sys_prompt,
        # without these each call carried ~85k input tokens of harness, user memory and mcp
        # config for a 2-5k token prompt; with them it is ~650 (measured, docs/design.md)
        "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
    ]  # fmt: skip
    run = runner or _subprocess_runner

    def once() -> tuple[str, dict[str, Any]]:
        with _sem:
            rc, out, err = run(argv, prompt)
        try:
            head = json.loads(out)
        except json.JSONDecodeError:
            head = None
        if isinstance(head, dict) and head.get("api_error") == "usage_limit_reached":
            raise UsageLimit(str(head.get("result"))[:200])
        if rc != 0:
            raise LLMError(f"exit {rc}: {err.strip()[:200] or out.strip()[:200]}")
        try:
            data = json.loads(out)
        except json.JSONDecodeError as e:
            raise LLMError(f"bad json from cli: {out[:200]}") from e
        if data.get("is_error"):
            raise LLMError(f"cli error: {str(data.get('result'))[:200]}")
        return str(data.get("result", "")), data

    t0 = time.time()
    text, data = _with_retries(once, sleep)
    wall = time.time() - t0
    u = data.get("usage") or {}
    rec = {
        "text": text,
        "usage": u,
        "cost_usd": data.get("total_cost_usd"),
    }
    _store(key, rec)
    _tls.last = _stats(False, wall, u)
    _log({
        "ts": time.time(), "model": model, "cached": False, "wall_s": round(wall, 2),
        "tokens_in": (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                      + u.get("cache_read_input_tokens", 0)),
        "tokens_out": u.get("output_tokens"), "cost_usd": data.get("total_cost_usd"),
        "prompt_sig": sig,
    })  # fmt: skip
    return text


def call_many(
    requests: list[dict[str, Any]], workers: int = 3, **common: Any
) -> list[str | LLMError]:
    """Each request is kwargs for call(). Failures come back as LLMError values, in order."""

    def one(req: dict[str, Any]) -> str | LLMError:
        try:
            return call(**{**common, **req})
        except LLMError as e:
            return e

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(one, requests))


def ollama_call(
    prompt: str,
    model: str | None = None,
    *,
    post: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    sleep: Callable[[int], None] = _sleep_backoff,
) -> str:
    mdl = model or OLLAMA_MODEL
    key = _key(mdl, None, prompt, False)
    hit = _cached(key)
    if hit is not None:
        _log({"ts": time.time(), "model": mdl, "cached": True, "wall_s": 0.0,
              "prompt_sig": key[:12]})  # fmt: skip
        return hit["text"]
    body = {
        "model": mdl, "prompt": prompt, "stream": False,
        "options": {"temperature": 0, "seed": 42},
    }  # fmt: skip

    def default_post(b: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            OLLAMA_URL, data=json.dumps(b).encode(), headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read())
        except OSError as e:
            raise LLMError(f"ollama: {e}") from e

    t0 = time.time()
    data = _with_retries(lambda: (post or default_post)(body), sleep)
    text = str(data.get("response", ""))
    _store(key, {"text": text, "usage": {}, "cost_usd": 0})
    _log({"ts": time.time(), "model": mdl, "cached": False,
          "wall_s": round(time.time() - t0, 2), "tokens_in": data.get("prompt_eval_count"),
          "tokens_out": data.get("eval_count"), "prompt_sig": key[:12]})  # fmt: skip
    return text


def cache_path() -> Path:
    return CACHE_DIR
