from __future__ import annotations

import json

import pytest

from brain import llm


@pytest.fixture(autouse=True)
def tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "llm")
    monkeypatch.setattr(llm, "LOG_PATH", tmp_path / "log.jsonl")


def test_env_moves_cache_and_log(tmp_path, monkeypatch):
    import importlib

    monkeypatch.setenv("BRAIN_LLM_CACHE_DIR", str(tmp_path / "other_cache"))
    monkeypatch.setenv("BRAIN_LLM_LOG", str(tmp_path / "other.jsonl"))
    try:
        importlib.reload(llm)
        assert llm.cache_path() == tmp_path / "other_cache"
        assert llm.LOG_PATH == tmp_path / "other.jsonl"
    finally:
        monkeypatch.undo()
        importlib.reload(llm)
    assert llm.CACHE_DIR.name == "llm" and llm.LOG_PATH.name == "llm_log.jsonl"


def test_cache_salt_changes_key_only_when_set(monkeypatch):
    import hashlib

    monkeypatch.delenv("BRAIN_LLM_CACHE_SALT", raising=False)
    base = llm._key("m", "s", "p", False)
    legacy = hashlib.sha256(json.dumps(["m", "s", "p", False]).encode()).hexdigest()
    assert base == legacy
    monkeypatch.setenv("BRAIN_LLM_CACHE_SALT", "")
    assert llm._key("m", "s", "p", False) == base
    monkeypatch.setenv("BRAIN_LLM_CACHE_SALT", "rerun1")
    salted = llm._key("m", "s", "p", False)
    assert salted != base
    monkeypatch.setenv("BRAIN_LLM_CACHE_SALT", "rerun2")
    assert llm._key("m", "s", "p", False) not in (base, salted)


def ok(text: str) -> str:
    return json.dumps({"result": text, "usage": {"input_tokens": 3, "output_tokens": 1}})


def test_cache_hit_skips_subprocess():
    calls = []

    def runner(argv, stdin):
        calls.append(stdin)
        return 0, ok("hello"), ""

    assert llm.call("haiku", "hi", runner=runner) == "hello"
    assert llm.call("haiku", "hi", runner=runner) == "hello"
    assert len(calls) == 1
    log = [json.loads(x) for x in llm.LOG_PATH.read_text().splitlines()]
    assert [r["cached"] for r in log] == [False, True]


def test_last_call_reports_cache_and_tokens():
    def runner(argv, stdin):
        return 0, ok("x"), ""

    llm.call("haiku", "stats", runner=runner)
    first = llm.last_call()
    llm.call("haiku", "stats", runner=runner)
    second = llm.last_call()
    assert first["cached"] is False and first["tokens_in"] == 3 and first["tokens_out"] == 1
    assert second["cached"] is True and second["wall_s"] == 0.0


def test_usage_limit_is_not_retried():
    n = []

    def runner(argv, stdin):
        n.append(1)
        body = {"is_error": True, "api_error": "usage_limit_reached", "result": "5-hour limit"}
        return 1, json.dumps(body), ""

    with pytest.raises(llm.UsageLimit):
        llm.call("sonnet", "x", runner=runner, sleep=lambda a: None)
    assert len(n) == 1


def test_backoff_retries_then_succeeds():
    seq = [(1, "", "overloaded"), (1, "", "429"), (0, ok("fine"), "")]
    sleeps = []

    def runner(argv, stdin):
        return seq.pop(0)

    assert llm.call("sonnet", "x", runner=runner, sleep=sleeps.append) == "fine"
    assert sleeps == [0, 1]


def test_gives_up_after_max_tries():
    n = []

    def runner(argv, stdin):
        n.append(1)
        return 1, "", "boom"

    with pytest.raises(llm.LLMError):
        llm.call("haiku", "y", runner=runner, sleep=lambda a: None)
    assert len(n) == llm.MAX_TRIES


def test_ollama_cache():
    n = []

    def post(body):
        n.append(body["options"])
        return {"response": "pong"}

    assert llm.ollama_call("ping", post=post) == "pong"
    assert llm.ollama_call("ping", post=post) == "pong"
    assert n == [{"temperature": 0, "seed": 42}]
