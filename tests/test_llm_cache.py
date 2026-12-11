from __future__ import annotations

import json

import pytest

from brain import llm


@pytest.fixture(autouse=True)
def tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "llm")
    monkeypatch.setattr(llm, "LOG_PATH", tmp_path / "log.jsonl")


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
