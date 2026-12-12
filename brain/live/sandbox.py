from __future__ import annotations

import atexit
import itertools
import re
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from brain.db import load_yaml
from brain.live.api import call, sign_in
from brain.live.containers import docker, wait_ready
from brain.live.seed import USERS

PREFIX = "pbi-"
PORT_POOL = range(5301, 5321)
MAX_SANDBOXES = 3  # matches the 3-worker eval pool
MODES = ("pub", "priv")
ACTORS = ("admin", "alice", "bob", "carol", "guest")
# local-only throwaway credentials, same idea as seed.USERS
PASSWORDS = {**USERS, "carol": "pbl-carol-pw1"}

_sem = threading.BoundedSemaphore(MAX_SANDBOXES)
_lock = threading.Lock()
_used_ports: set[int] = set()
_live: dict[str, Sandbox] = {}
_counter = itertools.count(1)


@dataclass
class Sandbox:
    name: str
    release: str
    mode: str
    port: int
    tokens: dict[str, str] = field(default_factory=dict, repr=False)  # no entry for guest
    start_s: float = 0.0
    seed_s: float = 0.0

    @property
    def base(self) -> str:
        return f"http://localhost:{self.port}"


def _slug(run_id: str) -> str:
    return re.sub(r"[^a-z0-9]", "", run_id.lower())[:16] or "run"


def _port_taken(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _take_port() -> int:
    with _lock:
        for p in PORT_POOL:
            if p not in _used_ports and not _port_taken(p):
                _used_ports.add(p)
                return p
    raise RuntimeError("no free port in 5301-5320")


def _env(release: str, mode: str, port: int) -> dict[str, str]:
    # R1 treats "instance url is set" as public mode; R2 keeps its access-setting default
    if release == "R1" and mode == "pub":
        return {"MEMOS_INSTANCE_URL": f"http://localhost:{port}"}
    return {}


def _seed_users(sb: Sandbox) -> None:
    # the first signup becomes host, so admin goes first
    for u in ("admin", "alice", "bob", "carol"):
        r = call(sb.base, "POST", "/api/v1/users", body={
            "username": u, "password": PASSWORDS[u], "role": "ADMIN" if u == "admin" else "USER"})  # fmt: skip
        if r.status != 200:
            raise RuntimeError(f"sandbox seed: create {u} failed: {r.status} {r.text[:200]}")
    sb.tokens = {u: sign_in(sb.base, u, PASSWORDS[u]) for u in ("admin", "alice", "bob", "carol")}


def acquire(release: str, mode: str, run_id: str) -> Sandbox:
    """Start a fresh container, seed users only, return it. Caller must release() it."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    image = load_yaml("releases.yaml")[release]["image"]
    _sem.acquire()
    port: int | None = None
    sb: Sandbox | None = None
    try:
        port = _take_port()
        name = f"{PREFIX}{_slug(run_id)}-{next(_counter)}"
        sb = Sandbox(name, release, mode, port)
        t0 = time.time()
        args = ["run", "-d", "--name", name, "-p", f"{port}:5230"]
        for k, v in _env(release, mode, port).items():
            args += ["-e", f"{k}={v}"]
        _live[name] = sb  # registered first so atexit covers a half-started container
        docker(*args, image)  # no volume: data dies with the container
        wait_ready(sb.base)
        sb.start_s = round(time.time() - t0, 2)
        t1 = time.time()
        _seed_users(sb)
        sb.seed_s = round(time.time() - t1, 2)
        return sb
    except BaseException:
        if sb is not None:
            release_sandbox(sb)
        else:
            if port is not None:
                _used_ports.discard(port)
            _sem.release()
        raise


def release_sandbox(sb: Sandbox) -> None:
    """Remove the container and give back the port and the slot. Safe to call twice."""
    if not sb.name.startswith(PREFIX):
        raise ValueError("refusing to touch a container that is not mine")
    with _lock:
        if _live.pop(sb.name, None) is None:
            return
    try:
        docker("rm", "-f", sb.name, check=False)
    finally:
        _used_ports.discard(sb.port)
        _sem.release()


@contextmanager
def session(release: str, mode: str, run_id: str) -> Iterator[Sandbox]:
    sb = acquire(release, mode, run_id)
    try:
        yield sb
    finally:
        release_sandbox(sb)


def _cleanup_all() -> None:
    for sb in list(_live.values()):
        try:
            release_sandbox(sb)
        except Exception as e:  # noqa: BLE001  exit path; keep removing the rest
            print(f"sandbox cleanup failed for {sb.name}: {e}")


atexit.register(_cleanup_all)


def list_mine() -> list[str]:
    out = docker("ps", "-a", "--filter", f"name={PREFIX}", "--format", "{{.Names}}").stdout
    return [n for n in out.split() if n.startswith(PREFIX)]


def clean() -> list[str]:
    """List first, then remove, as two separate docker calls. Only names starting pbi-."""
    names = list_mine()
    for n in names:
        docker("rm", "-f", n, check=False)
    return names
