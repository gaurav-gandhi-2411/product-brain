from __future__ import annotations

import base64
from collections.abc import Callable
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from brain.db import ROOT
from brain.live.containers import Spec
from brain.live.records import caption, dom_hash, now_iso
from brain.live.seed import USERS, token_of

FULL = ROOT / "data" / "shots_full"
SMALL = ROOT / "out" / "screens"
MAX_SMALL_BYTES = 150_000
DOM_CHARS = 4000
SHARE_BTN = ["[aria-label='Manage share links']", "[title='Manage share links']"]
IMG_BTN = ["[aria-label='Share as image']", "[title='Share as image']"]
PUBLIC_BTN = ["button:has-text('Public')", "[aria-label='Public']"]  # R2 labels the icon only
FULL_MAX_H = 3200  # tall pages get clipped so the committed copy stays small

# jpeg via canvas: no PIL in this venv and I did not want a new dependency for a resize
_RESIZE_JS = """async ([b64, w, q]) => {
  const img = new Image();
  img.src = 'data:image/png;base64,' + b64;
  await img.decode();
  const h = Math.round(img.height * w / img.width);
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const x = c.getContext('2d');
  x.fillStyle = '#fff'; x.fillRect(0, 0, w, h);
  x.drawImage(img, 0, 0, w, h);
  return c.toDataURL('image/jpeg', q).split(',')[1];
}"""


def shrink(helper: Page, png: bytes, width: int = 800) -> bytes:
    b64 = base64.b64encode(png).decode()
    for q in (0.7, 0.55, 0.4, 0.3):
        out = base64.b64decode(helper.evaluate(_RESIZE_JS, [b64, width, q]))
        if len(out) <= MAX_SMALL_BYTES:
            return out
    return out


def login(ctx: BrowserContext, base: str, user: str) -> None:
    print(f"  login {user}", flush=True)
    p = ctx.new_page()
    p.goto(f"{base}/auth", wait_until="networkidle")
    p.locator("input[type=text], input:not([type])").first.fill(user)
    p.locator("input[type=password]").first.fill(USERS[user])
    p.get_by_role("button", name="Sign in").click()
    p.wait_for_url(lambda u: "/auth" not in u, timeout=15000)
    p.wait_for_timeout(1000)
    p.close()


class Crawler:
    def __init__(self, release: str, mode: str, base: str, helper: Page) -> None:
        self.release, self.mode, self.base, self.helper = release, mode, base, helper
        self.shots: list[dict[str, Any]] = []
        self.skipped: list[str] = []

    def capture(
        self, page: Page, role: str, name: str, route: str,
        prep: Callable[[Page], None] | None = None,
    ) -> None:  # fmt: skip
        try:
            print(f"  capture {self.mode}/{role}/{name}", flush=True)
            files: list[str] = []

            def on_resp(r: Any) -> None:
                if "/file/" in r.url:
                    files.append(f"{r.status} {r.url.replace(self.base, '')}")

            page.on("response", on_resp)
            page.goto(self.base + route, wait_until="load", timeout=20000)
            page.wait_for_timeout(1800)  # no networkidle: signed-in pages keep a stream open
            if prep:
                prep(page)
                page.wait_for_timeout(500)
            sid = f"ui:{self.release}:{self.mode}:{role}:{name}"
            fname = f"{self.mode}_{role}_{name}"
            h = page.evaluate("document.documentElement.scrollHeight")
            full = page.screenshot(
                full_page=True,
                clip={"x": 0, "y": 0, "width": 1280, "height": min(h, FULL_MAX_H)} if h > FULL_MAX_H
                else None,
            )  # fmt: skip
            FULL.joinpath(self.release).mkdir(parents=True, exist_ok=True)
            (FULL / self.release / f"{fname}.png").write_bytes(full)
            small_dir = SMALL / self.release
            small_dir.mkdir(parents=True, exist_ok=True)
            (small_dir / f"{fname}.jpg").write_bytes(shrink(self.helper, full))
            page.remove_listener("response", on_resp)
            text = page.evaluate("document.body.innerText") or ""
            text = text.strip()[:DOM_CHARS]
            heading = page.evaluate(
                "(document.querySelector('h1,h2,h3')||{}).innerText || ''"
            ).strip()  # fmt: skip
            self.shots.append({
                "id": sid, "release": self.release, "mode": self.mode, "role": role,
                "route": route, "caption": caption(page.title(), heading, role, route),
                "dom_hash": dom_hash(text), "path": f"out/screens/{self.release}/{fname}.jpg",
                "dom_text": text, "at": now_iso(), "files": files,
            })  # fmt: skip
        except Exception as e:  # noqa: BLE001  keep crawling; skips go in the report
            self.skipped.append(f"{self.mode}/{role}/{name}: {type(e).__name__}: {str(e)[:120]}")


def _click_first(page: Page, selectors: list[str]) -> None:
    for s in selectors:
        loc = page.locator(s)
        if loc.count():
            loc.first.click()
            return
    raise RuntimeError(f"none of {selectors} found")


def _open_share(page: Page, selectors: list[str], item: str) -> None:
    """R1 has a button per action; R2 has one Share button whose menu lists them."""
    for s in selectors:
        if page.locator(s).count():
            page.locator(s).first.click()
            return
    page.get_by_role("button", name="Share", exact=True).first.click()
    page.get_by_text(item, exact=True).first.click()


def crawl_mode(
    browser: Browser, helper: Page, release: str, spec: Spec, seed: dict[str, Any],
    roles: list[str],
) -> tuple[list[dict[str, Any]], list[str]]:  # fmt: skip
    c = Crawler(release, spec.mode, spec.base, helper)
    m = {k: v.split("/")[1] for k, v in seed["memos"].items()}
    pub_t = token_of(seed["shares"]["private"])
    prot_t = token_of(seed["shares"]["protected"])
    ctx_opts = {"viewport": {"width": 1280, "height": 800}}

    if "guest" in roles:
        g = browser.new_context(**ctx_opts).new_page()
        for name, route in [
            ("signin", "/auth"), ("explore", "/explore"), ("memo_public", f"/memos/{m['public']}"),
            ("memo_protected", f"/memos/{m['protected']}"),
            ("memo_private", f"/memos/{m['private']}"), ("user_alice", "/u/alice"),
            ("share_private", f"/memos/shares/{pub_t}"),
            ("share_protected", f"/memos/shares/{prot_t}"),
            ("share_bad", "/memos/shares/notatoken123"),
            ("rss_explore", "/explore/rss.xml"), ("rss_alice", "/u/alice/rss.xml"),
            ("home", "/"), ("setting", "/setting"),
        ]:  # fmt: skip
            c.capture(g, "guest", name, route)
        g.context.close()

    for user in [r for r in roles if r != "guest"]:
        ctx = browser.new_context(**ctx_opts)
        login(ctx, spec.base, user)
        pg = ctx.new_page()
        c.capture(pg, user, "home", "/")
        c.capture(pg, user, "explore", "/explore")
        c.capture(pg, user, "user_alice", "/u/alice")
        if user == "alice":
            c.capture(pg, user, "editor_visibility", "/",
                      lambda p: _click_first(p, ["button:has-text('Private')"]))  # fmt: skip
            c.capture(pg, user, "memo_private", f"/memos/{m['private']}")
            c.capture(pg, user, "memo_visibility_menu", f"/memos/{m['public']}",
                      lambda p: _click_first(p, PUBLIC_BTN))  # fmt: skip
            c.capture(pg, user, "share_panel", f"/memos/{m['private']}",
                      lambda p: _open_share(p, SHARE_BTN, 'Manage share links'))  # fmt: skip
            c.capture(pg, user, "share_panel_created", f"/memos/{m['protected']}",
                      lambda p: (_open_share(p, SHARE_BTN, 'Manage share links'),
                                 p.get_by_role("button", name="Create new link").click()))  # fmt: skip
            c.capture(pg, user, "share_image_dialog", f"/memos/{m['public']}",
                      lambda p: _open_share(p, IMG_BTN, 'Share as image'))  # fmt: skip
            c.capture(pg, user, "memo_protected", f"/memos/{m['protected']}")
            c.capture(pg, user, "setting_account", "/setting#my-account")
            c.capture(pg, user, "setting_preference", "/setting#preference")
            c.capture(pg, user, "archived", "/archived")
        if user == "admin":
            c.capture(pg, user, "memo_alice_private", f"/memos/{m['private']}")
            c.capture(pg, user, "memo_alice_public", f"/memos/{m['public']}")
            for sec in ("system", "member", "memo", "preference", "storage"):
                c.capture(pg, user, f"setting_{sec}", f"/setting#{sec}")
        if user == "bob":
            c.capture(pg, user, "memo_alice_private", f"/memos/{m['private']}")
            c.capture(pg, user, "memo_alice_protected", f"/memos/{m['protected']}")
        ctx.close()
    return c.shots, c.skipped


def run_crawl(
    release: str, specs: dict[str, Spec], seeds: dict[str, Any],
) -> list[dict[str, Any]]:  # fmt: skip
    shots: list[dict[str, Any]] = []
    skipped: list[str] = []
    plan = {"pub": ["guest", "admin", "alice", "bob"], "priv": ["guest", "admin", "alice"]}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        helper = browser.new_page()
        for mode, roles in plan.items():
            s, k = crawl_mode(browser, helper, release, specs[mode], seeds[mode], roles)
            shots += s
            skipped += k
        browser.close()
    Path(ROOT / "data" / "raw" / f"crawl_skipped_{release}.txt").write_text(
        "\n".join(skipped), encoding="utf-8"
    )  # fmt: skip
    print(f"crawl: {len(shots)} captured, {len(skipped)} skipped")
    for s in skipped:
        print("  skipped", s)
    return shots
