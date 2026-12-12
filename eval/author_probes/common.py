"""Shared helpers for the question-author probes (plain standard library).

The probes drive throwaway Memos containers named pbq-*; every credential below is a local
test credential for those ephemeral containers and has no value anywhere else.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

PORTS = {
    ("r1", "pub"): 5271,
    ("r1", "priv"): 5272,
    ("r2", "pub"): 5273,
    ("r2", "priv"): 5274,
}
LOCAL_TEST_PASSWORD = "pbq-local-test-pw-1"  # local test credential, ephemeral containers only

_JWT = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+")
_SHARE_PATH = re.compile(r"(/shares/)([A-Za-z0-9]{10,})")
_SHARE_QS = re.compile(r"(share_token=)([A-Za-z0-9]{10,})")


class Masker:
    """Replaces share tokens and access tokens by stable placeholders in printed output."""

    def __init__(self) -> None:
        self.known: dict[str, str] = {}

    def register(self, secret: str, label: str) -> None:
        if secret:
            self.known[secret] = f"<{label}>"

    def __call__(self, text: str) -> str:
        for secret, label in self.known.items():
            text = text.replace(secret, label)
        text = _JWT.sub("<jwt>", text)
        text = _SHARE_PATH.sub(r"\1<tok>", text)
        return _SHARE_QS.sub(r"\1<tok>", text)


MASK = Masker()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class Client:
    """A tiny JSON-over-HTTP client bound to one container and one identity."""

    def __init__(self, base: str, token: str | None = None) -> None:
        self.base = base
        self.token = token

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        raw: bool = False,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any, dict[str, str]]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            resp = OPENER.open(req, timeout=30)
            status, payload, hdrs = resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as err:
            status, payload, hdrs = err.code, err.read(), dict(err.headers)
        if raw:
            return status, payload, hdrs
        text = payload.decode("utf-8", "replace")
        try:
            return status, json.loads(text), hdrs
        except ValueError:
            return status, text, hdrs


def sign_in(base: str, username: str, password: str = LOCAL_TEST_PASSWORD) -> Client:
    cli = Client(base)
    status, body, _ = cli.call(
        "POST",
        "/api/v1/auth/signin",
        {"passwordCredentials": {"username": username, "password": password}},
    )
    if status != 200:
        raise RuntimeError(f"sign-in failed for {username}: {status} {MASK(str(body))[:200]}")
    cli.token = body["accessToken"]
    MASK.register(cli.token, f"{username}-token")
    return cli


def ensure_user(base: str, admin: Client | None, username: str, role: str) -> Client:
    """Create the user if missing (first user becomes admin), then sign in."""
    anon = Client(base)
    try:
        return sign_in(base, username)
    except RuntimeError:
        pass  # not created yet
    status, body, _ = (admin or anon).call(
        "POST",
        "/api/v1/users",
        {"username": username, "password": LOCAL_TEST_PASSWORD, "role": role},
    )
    if status not in (200, 409) and "already" not in str(body).lower() and status != 400:
        raise RuntimeError(f"create {username}: {status} {MASK(str(body))[:200]}")
    return sign_in(base, username)


def excerpt(body: Any, limit: int = 220) -> str:
    text = body if isinstance(body, str) else json.dumps(body, separators=(",", ":"))
    return MASK(text)[:limit]


class Recorder:
    """Collects masked observations and writes them to observations_<release>.json."""

    def __init__(self, release: str) -> None:
        self.release = release
        self.rows: list[dict[str, Any]] = []

    def rec(
        self,
        tag: str,
        mode: str,
        actor: str,
        method: str,
        path: str,
        status: int,
        body: Any = None,
        note: str = "",
        limit: int = 160,
    ) -> None:
        row: dict[str, Any] = {
            "tag": tag,
            "mode": mode,
            "actor": actor,
            "request": MASK(f"{method} {path}"),
            "status": status,
            "observed": excerpt(body, limit) if body is not None else "",
        }
        if note:
            row["note"] = note
        self.rows.append(row)
        print(tag, mode, actor, row["request"], status, row["observed"][:110])

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.rows, fh, indent=1)
