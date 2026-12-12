from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from brain.db import ROOT
from brain.live.crawl import shrink
from brain.live.sandbox import ACTORS, PASSWORDS, Sandbox
from brain.redact import mask

SHOTS = ROOT / "data" / "shots_live"
BODY_MAX = 600
DOM_MAX = 1500
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
HTTP_TIMEOUT_MS = 20_000
NAV_TIMEOUT_MS = 20_000


class GuardError(ValueError):
    """A tool call that the guards refuse. Reported back to the model as a step result."""


def check_path(path: Any) -> str:
    """Paths are relative to the sandbox base; anything that could leave it is refused."""
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        raise GuardError("path must start with a single '/' and stay on the sandbox")
    head = path.split("?", 1)[0]
    if "://" in head or "\\" in path or "@" in head:
        raise GuardError("path must not contain a scheme, backslash or userinfo")
    return path


def check_actor(actor: Any) -> str:
    if actor not in ACTORS:
        raise GuardError(f"actor must be one of {list(ACTORS)}")
    return str(actor)


def _same_origin(url: str, base: str) -> bool:
    a, b = urlparse(url), urlparse(base)
    return (a.scheme, a.hostname, a.port) == (b.scheme, b.hostname, b.port)


class Tools:
    """http and browser against one sandbox. Playwright objects are thread-bound, so one Tools
    belongs to the thread that made it."""

    def __init__(self, sb: Sandbox, shots_dir: Path = SHOTS) -> None:
        self.sb = sb
        self.shots_dir = shots_dir
        self._pw: Playwright | None = None
        self._req: dict[str, Any] = {}
        self._browser: Browser | None = None
        self._helper: Page | None = None

    def _start(self) -> Playwright:
        if self._pw is None:
            self._pw = sync_playwright().start()
        return self._pw

    def http(
        self, actor: str, method: str, path: str, json: Any = None, query: Any = None
    ) -> dict[str, Any]:
        check_actor(actor)
        check_path(path)
        method = str(method).upper()
        if method not in METHODS:
            raise GuardError(f"method must be one of {list(METHODS)}")
        if query is not None and not isinstance(query, dict):
            raise GuardError("query must be an object")
        pw = self._start()
        if actor not in self._req:
            hdr = {"Authorization": f"Bearer {self.sb.tokens[actor]}"} if actor != "guest" else {}
            self._req[actor] = pw.request.new_context(extra_http_headers=hdr)
        r = self._req[actor].fetch(
            self.sb.base + path, method=method, params=query, data=json,
            max_redirects=0, fail_on_status_code=False, timeout=HTTP_TIMEOUT_MS,
        )  # fmt: skip
        raw = r.body().decode("utf-8", "replace")
        heads = {k: v for k, v in r.headers.items() if k in ("location", "content-type")}
        return {"status": r.status, "headers": mask(str(heads)), "body_excerpt": mask(raw)[:BODY_MAX],
                "raw": raw[:20_000]}  # fmt: skip

    def _browser_up(self) -> Browser:
        if self._browser is None:
            self._browser = self._start().chromium.launch(headless=True)
            self._helper = self._browser.new_page()
        return self._browser

    def browser(self, actor: str, route: str, shot_id: str | None = None) -> dict[str, Any]:
        check_actor(actor)
        check_path(route)
        br = self._browser_up()
        base = self.sb.base
        ctx = br.new_context(viewport={"width": 1280, "height": 800})
        try:
            # nothing leaves the sandbox, so a page cannot pull anything from the network
            ctx.route("**/*", lambda rt: rt.continue_() if _same_origin(rt.request.url, base)
                      or rt.request.url.startswith("data:") else rt.abort())  # fmt: skip
            if actor != "guest":
                r = ctx.request.post(
                    base + "/api/v1/auth/signin",
                    data={"passwordCredentials": {"username": actor, "password": PASSWORDS[actor]}},
                    timeout=HTTP_TIMEOUT_MS,
                )
                if not ctx.cookies():
                    # the gateway hands the refresh cookie over as a grpc metadata header, so the
                    # jar stays empty; copy the first name=value pair into the context by hand
                    raw = r.headers.get("set-cookie") or r.headers.get("grpc-metadata-set-cookie")
                    name, _, val = (raw or "").split(";", 1)[0].partition("=")
                    if name and val:
                        ctx.add_cookies([{"name": name.strip(), "value": val.strip(), "url": base}])
            page = ctx.new_page()
            resp = page.goto(base + route, wait_until="load", timeout=NAV_TIMEOUT_MS)
            page.wait_for_timeout(1500)  # the app renders after its first api calls
            text = (page.evaluate("document.body.innerText") or "").strip()
            out: dict[str, Any] = {
                "status": resp.status if resp else 0, "final_path": urlparse(page.url).path,
                "title": mask(page.title()), "dom_text": mask(text)[:DOM_MAX],
                "screenshot_id": None,
            }  # fmt: skip
            if shot_id:
                png = page.screenshot(full_page=False)
                assert self._helper is not None
                self.shots_dir.mkdir(parents=True, exist_ok=True)
                fname = shot_id.replace(":", "_") + ".jpg"
                (self.shots_dir / fname).write_bytes(shrink(self._helper, png))
                out["screenshot_id"] = shot_id
            return out
        finally:
            ctx.close()

    def close(self) -> None:
        for c in self._req.values():
            c.dispose()
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()
        self._req, self._browser, self._pw = {}, None, None
