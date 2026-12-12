"""Shared helpers for the triage-set repros (plain standard library).

The repros drive throwaway Memos containers named pbt-r1 (0.30.0, port 5281) and pbt-r2
(0.31.0, port 5282). The credentials below are local test credentials for those ephemeral
containers and have no value anywhere else.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from brain.redact import mask

BASES = {"r1": "http://localhost:5281", "r2": "http://localhost:5282"}
LOCAL_TEST_PASSWORD = "pbt-local-test-pw-1"  # local test credential, ephemeral containers only
OBS_PATH = Path(__file__).with_name("observations.json")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class Client:
    """A tiny HTTP client bound to one container and one identity."""

    def __init__(self, base: str, token: str | None = None) -> None:
        self.base = base
        self.token = token
        self.cookie: str | None = None

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
    ) -> tuple[int, Any, dict[str, str]]:
        payload = json.dumps(body).encode() if body is not None else data
        req = urllib.request.Request(self.base + path, data=payload, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            resp = _OPENER.open(req, timeout=40)
            status, raw, hdrs = resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as err:
            status, raw, hdrs = err.code, err.read(), dict(err.headers)
        text = raw.decode("utf-8", "replace")
        try:
            return status, json.loads(text), hdrs
        except ValueError:
            return status, text, hdrs


def sign_in(base: str, username: str) -> Client:
    cli = Client(base)
    status, body, _ = cli.call(
        "POST",
        "/api/v1/auth/signin",
        {"passwordCredentials": {"username": username, "password": LOCAL_TEST_PASSWORD}},
    )
    if status != 200:
        raise RuntimeError(f"sign-in failed for {username}: {status} {mask(str(body))[:200]}")
    cli.token = body["accessToken"]
    return cli


def ensure_user(base: str, admin: Client | None, username: str, role: str) -> Client:
    """Create the user if missing (the first user becomes admin), then sign in."""
    try:
        return sign_in(base, username)
    except RuntimeError:
        pass  # not created yet
    who = admin or Client(base)
    status, body, _ = who.call(
        "POST",
        "/api/v1/users",
        {"username": username, "password": LOCAL_TEST_PASSWORD, "role": role},
    )
    if status not in (200, 409):
        raise RuntimeError(f"create {username}: {status} {mask(str(body))[:200]}")
    return sign_in(base, username)


def excerpt(body: Any, limit: int = 220) -> str:
    text = body if isinstance(body, str) else json.dumps(body, separators=(",", ":"))
    return mask(text)[:limit]


class Recorder:
    """Collects masked observations; save() merges them into observations.json by id."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def rec(
        self,
        obs_id: str,
        release: str,
        request: str,
        status: int,
        body: Any = None,
        note: str = "",
        limit: int = 200,
    ) -> None:
        row: dict[str, Any] = {
            "id": obs_id,
            "release": release,
            "request": mask(request),
            "status": status,
            "observed": excerpt(body, limit) if body is not None else "",
        }
        if note:
            row["note"] = note
        self.rows.append(row)
        print(obs_id, release, row["request"], status, row["observed"][:100])

    def save(self) -> None:
        old = json.loads(OBS_PATH.read_text(encoding="utf-8")) if OBS_PATH.exists() else []
        keep = [r for r in old if r["id"] not in {n["id"] for n in self.rows}]
        merged = sorted(keep + self.rows, key=lambda r: r["id"])
        OBS_PATH.write_text(json.dumps(merged, indent=1) + "\n", encoding="utf-8")
