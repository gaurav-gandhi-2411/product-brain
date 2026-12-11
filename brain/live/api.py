from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a: Any, **k: Any) -> None:  # type: ignore[override]
        return None  # I want to see the 3xx, not what it points at


_OPENER = urllib.request.build_opener(_NoRedirect)


@dataclass
class Resp:
    status: int
    text: str
    headers: dict[str, str] = field(default_factory=dict)
    raw: bytes = b""

    def json(self) -> Any:
        try:
            return json.loads(self.text)
        except ValueError:
            return None


def call(
    base: str,
    method: str,
    path: str,
    *,
    token: str | None = None,
    body: Any = None,
    timeout: float = 20.0,
) -> Resp:
    """One HTTP call. Never raises on 4xx/5xx; status 0 means the connection failed."""
    data = None
    headers: dict[str, str] = {}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            raw = r.read()
            return Resp(r.status, raw.decode("utf-8", "replace"), dict(r.headers), raw)
    except urllib.error.HTTPError as e:
        raw = e.read()
        return Resp(e.code, raw.decode("utf-8", "replace"), dict(e.headers), raw)
    except OSError as e:
        return Resp(0, f"connection error: {e}")


def sign_in(base: str, username: str, password: str) -> str:
    r = call(base, "POST", "/api/v1/auth/signin",
             body={"passwordCredentials": {"username": username, "password": password}})  # fmt: skip
    j = r.json()
    if r.status != 200 or not j:
        raise RuntimeError(f"sign-in failed for {username}: {r.status} {r.text[:200]}")
    return str(j["accessToken"])
