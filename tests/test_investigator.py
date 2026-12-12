from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from brain import db
from brain.live import investigator as inv
from brain.live import sandbox as sbx
from brain.live.tools import GuardError, check_actor, check_path
from brain.retrieve import Hit, endpoint_hints


class FakeSb:
    base = "http://localhost:5301"
    start_s, seed_s = 1.0, 0.5


@contextmanager
def fake_session(release: str, mode: str, run_id: str):  # type: ignore[no-untyped-def]
    yield FakeSb()


class FakeTools:
    def __init__(self, sb: Any) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def http(self, actor: str, method: str, path: str, json: Any = None, query: Any = None):  # type: ignore[no-untyped-def]
        self.calls.append(("http", (actor, method, path)))
        if method == "POST":
            return {"status": 200, "body_excerpt": '{"name":"memos/abcdef123456"}',
                    "raw": '{"name":"memos/abcdef123456"}'}  # fmt: skip
        return {"status": 403 if actor == "guest" else 200, "body_excerpt": "x", "raw": "x"}

    def browser(self, actor: str, route: str, shot_id: str | None = None):  # type: ignore[no-untyped-def]
        self.calls.append(("browser", (actor, route)))
        return {"status": 200, "title": "t", "dom_text": "page", "screenshot_id": shot_id,
                "final_path": route}  # fmt: skip

    def close(self) -> None:
        pass


def scripted(msgs: list[dict[str, Any] | str]):  # type: ignore[no-untyped-def]
    it = iter(msgs)

    def fn(prompt: str, system: str) -> tuple[str, dict[str, Any]]:
        m = next(it)
        return (m if isinstance(m, str) else json.dumps(m)), {"cached": False, "wall_s": 0.1}

    return fn


def act(tool: str, **args: Any) -> dict[str, Any]:
    return {"thought_short": "t", "action": {"tool": tool, "args": args}}


DONE = {"thought_short": "t", "action": {"done": True, "findings": ["bob got 403"],
                                          "confidence": "high"}}  # fmt: skip


def run(msgs: list[Any], max_steps: int = 8) -> inv.Investigation:
    return inv.investigate("g", "alice", "R1", "pub", ["POST /api/v1/memos"], "r1", max_steps,
                           llm_fn=scripted(msgs), sandbox_session=fake_session,
                           tools_factory=FakeTools)  # fmt: skip


def test_loop_ends_on_done_and_records_observations() -> None:
    r = run([act("http", actor="alice", method="POST", path="/api/v1/memos", json={"c": 1}),
             act("http", actor="guest", method="GET", path="/api/v1/memos/abcdef123456"),
             act("browser", actor="bob", route="/m/abcdef123456"), DONE])  # fmt: skip
    assert r.stop == "done" and r.findings == ["bob got 403"]
    assert [o["id"] for o in r.observations] == ["live:R1:r1:1", "live:R1:r1:2", "live:R1:r1:3"]
    assert r.observations[2]["screenshot_id"] == "shot:R1:r1:3"
    assert r.stats["llm_calls"] == 4 and r.stats["screenshots"] == 1


def test_max_steps_stops_the_loop() -> None:
    step = act("http", actor="guest", method="GET", path="/healthz")
    r = run([step] * 10, max_steps=3)
    assert r.stop == "max_steps" and len(r.observations) == 3 and r.stats["llm_calls"] == 3


def test_guards_refuse_bad_actor_and_foreign_url_without_calling_tools() -> None:
    r = run([act("http", actor="mallory", method="GET", path="/x"),
             act("http", actor="guest", method="GET", path="http://evil.example/x"),
             act("http", actor="guest", method="GET", path="//evil.example/x"),
             act("shell", actor="guest"), "not json", DONE])  # fmt: skip
    assert r.stop == "done" and r.observations == []
    with pytest.raises(GuardError):
        check_actor("mallory")
    with pytest.raises(GuardError):
        check_path("/ok@evil.example")
    assert check_path("/api/v1/memos?x=http://a") == "/api/v1/memos?x=http://a"


def test_placeholders_replace_ids_seen_earlier() -> None:
    r = run([act("http", actor="alice", method="POST", path="/api/v1/memos", json={"c": 1}),
             act("http", actor="bob", method="GET", path="/api/v1/memos/abcdef123456"), DONE])  # fmt: skip
    assert r.steps[0]["args_template"]["path"] == "/api/v1/memos"
    assert r.steps[1]["args_template"]["path"] == "/api/v1/memos/{memo_1}"
    assert r.steps[1]["expects_status"] == 200


def test_signature_ignores_digits_quotes_and_case() -> None:
    a = inv.signature("R1", "pub", "alice", "As alice create 'Note A' and wait 5 s")
    b = inv.signature("R1", "pub", "alice", "as alice create 'other' and wait 9 S")
    assert a == b != inv.signature("R2", "pub", "alice", "as alice create 'x' and wait 5 s")


def test_persist_inserts_nodes_and_fts(tmp_path: Path) -> None:
    r = run([act("http", actor="alice", method="POST", path="/api/v1/memos"), DONE])
    con = db.connect(tmp_path / "b.db")
    ids = inv.persist(con, "r1", r)
    inv.persist(con, "r1", r)  # idempotent
    assert ids == ["live:R1:r1:1"]
    n = con.execute("SELECT count(*) FROM node WHERE id = ? AND type = 'Source'", ids).fetchone()
    f = con.execute("SELECT count(*) FROM text_fts WHERE kind = 'live_observation'").fetchone()
    assert n[0] == 1 and f[0] == 1


def test_run_ids_make_observation_ids_unique_across_runs() -> None:
    ids = []
    for rid in ("a1", "b2"):
        r = inv.investigate("g", "alice", "R1", run_id=rid, llm_fn=scripted(
            [act("http", actor="guest", method="GET", path="/p"), DONE]),
            sandbox_session=fake_session, tools_factory=FakeTools)  # fmt: skip
        ids += [o["id"] for o in r.observations]
    assert len(set(ids)) == 2


def test_adapter_returns_citable_observations() -> None:
    li = inv.LiveInvestigator(llm_fn=scripted([act("http", actor="guest", method="GET", path="/p"),
                                               DONE]), sandbox_session=fake_session,
                              tools_factory=FakeTools, run_id="zz")  # fmt: skip
    out = li("g", "guest", "R1", "read", hints=["GET /api/v1/memos"])
    assert out["error"] is None and out["observations"][0]["source_id"] == "live:R1:zz:1"
    assert out["observations"][0]["confidence"] == 0.95


def test_semaphore_caps_concurrent_sandboxes_at_three(monkeypatch: pytest.MonkeyPatch) -> None:
    now = peak = 0
    lock = threading.Lock()
    monkeypatch.setattr(sbx, "_sem", threading.BoundedSemaphore(sbx.MAX_SANDBOXES))
    monkeypatch.setattr(sbx, "load_yaml", lambda n: {"R1": {"image": "img"}})
    monkeypatch.setattr(sbx, "docker", lambda *a, **k: None)
    monkeypatch.setattr(sbx, "wait_ready", lambda *a, **k: None)
    monkeypatch.setattr(sbx, "_seed_users", lambda sb: None)
    monkeypatch.setattr(sbx, "_port_taken", lambda p: False)

    def worker(i: int) -> None:
        nonlocal now, peak
        with sbx.session("R1", "pub", f"t{i}"):
            with lock:
                now += 1
                peak = max(peak, now)
            time.sleep(0.05)
            with lock:
                now -= 1

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert peak == 3 and not sbx._live and not sbx._used_ports


def test_sandbox_refuses_foreign_container_names() -> None:
    with pytest.raises(ValueError):
        sbx.release_sandbox(sbx.Sandbox("other-db", "R1", "pub", 5301))


def test_endpoint_hints_come_from_code_doc_test_rows_and_are_capped() -> None:
    hs = [Hit("a", "R1", "code", 1.0, "route GET /api/v1/memos/{id}/shares, POST /api/v1/memos"),
          Hit("b", "R1", "issue", 1.0, "PATCH /api/v1/ignored"),
          Hit("c", "R1", "doc", 1.0, "see /api/v1/instance/settings/{name}.")]  # fmt: skip
    assert endpoint_hints(hs) == ["GET /api/v1/memos/{id}/shares", "POST /api/v1/memos",
                                  "/api/v1/instance/settings/{name}"]  # fmt: skip
    many = [Hit(str(i), "R1", "code", 1.0, f"GET /api/v1/x{i}") for i in range(30)]
    assert len(endpoint_hints(many)) == 10
