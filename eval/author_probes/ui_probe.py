"""Drive the real Memos web UI (headless chromium) and log the labels behind UI-path gold.

Usage: ui_probe.py r1|r2 <step>. Output: observations_<rel>_ui.json (masked) and printed lines.
The containers are local pbq-* test servers; the credentials are the local test credential.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from common import LOCAL_TEST_PASSWORD, MASK, PORTS, Client, sign_in
from playwright.sync_api import Page, sync_playwright

HERE = Path(__file__).parent
SCRATCH = Path(sys.argv[3]) if len(sys.argv) > 3 else HERE
ROWS: list[dict[str, Any]] = []


def log(tag: str, **fields: Any) -> None:
    row = {"tag": tag, **{k: MASK(str(v)) if isinstance(v, str) else v for k, v in fields.items()}}
    ROWS.append(row)
    print(MASK(json.dumps(row)[:600]))


def buttons(page: Page, scope: str = "body") -> list[str]:
    """Visible accessible names of buttons, menu items and links under a CSS scope."""
    js = (
        "(root) => Array.from(root.querySelectorAll("
        "'button,[role=menuitem],a,[role=tab],[role=option]'))"
        ".filter(e => e.offsetParent !== null)"
        ".map(e => (e.getAttribute('aria-label') || e.innerText || e.title || '').trim()"
        ".replace(/\\s+/g,' ').slice(0,40))"
        ".filter(Boolean)"
    )
    return page.eval_on_selector(scope, js)


def login(page: Page, base: str, user: str) -> None:
    page.goto(base + "/auth", wait_until="networkidle")
    page.fill("input[autocomplete='username'], input[placeholder*='sername' i]", user)
    page.fill("input[type=password]", LOCAL_TEST_PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_url(lambda url: "/auth" not in url, timeout=15000)
    page.wait_for_load_state("networkidle")


def main() -> None:
    rel, step = sys.argv[1], sys.argv[2]
    base = f"http://localhost:{PORTS[(rel, 'pub')]}"
    alice = sign_in(base, "alice")
    body: dict[str, Any] = {"content": f"UI probe memo {rel}\n\n#uiprobe", "visibility": "PUBLIC"}
    _, memo, _ = alice.call("POST", "/api/v1/memos", body)
    mid = str(memo["name"]).split("/")[-1]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1400, "height": 900})
        page = ctx.new_page()
        login(page, base, "alice")
        log("login-url", url=page.url)
        if step in ("share", "manage"):
            alice.call(
                "PATCH", f"/api/v1/memos/{mid}?updateMask=visibility", {"visibility": "PRIVATE"}
            )
        page.goto(f"{base}/memos/{mid}", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(SCRATCH / f"{rel}_{step}_detail.png"))
        log("detail-buttons", items=buttons(page))
        log("detail-text", text=re.sub(r"\s+", " ", page.inner_text("body"))[:500])
        if step in ("share", "a", "manage"):
            # Click each sidebar action by its accessible name and record what opens.
            for name in (
                ("Manage share links",)
                if step == "manage"
                else ("Copy Link", "Share as image", "Share", "Open share panel", "Open image")
            ):
                loc = page.get_by_role("button", name=name, exact=True)
                if loc.count() == 0:
                    log("no-button", name=name)
                    continue
                loc.first.click()
                page.wait_for_timeout(800)
                dialog = page.locator("[role=dialog]")
                log(
                    "clicked",
                    name=name,
                    dialog_count=dialog.count(),
                    dialog_text=re.sub(r"\s+", " ", dialog.first.inner_text())[:400]
                    if dialog.count()
                    else "",
                    dialog_buttons=buttons(page, "[role=dialog]") if dialog.count() else [],
                    toast=re.sub(r"\s+", " ", page.inner_text("body"))[-160:],
                )
                page.screenshot(path=str(SCRATCH / f"{rel}_{step}_{name.replace(' ', '_')}.png"))
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
        if step == "links":
            alice.call(
                "PATCH", f"/api/v1/memos/{mid}?updateMask=visibility", {"visibility": "PRIVATE"}
            )
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(2000)
            page.get_by_role("button", name="Manage share links", exact=True).click()
            page.wait_for_timeout(600)
            dlg = page.locator("[role=dialog]")
            dlg.get_by_role("combobox").first.click()
            page.wait_for_timeout(400)
            log(
                "expiry-options",
                items=[t.strip() for t in page.locator("[role=option]").all_inner_texts()],
            )
            page.keyboard.press("ArrowDown")
            page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
            page.wait_for_timeout(500)
            log("expiry-selected", text=re.sub(r"\s+", " ", dlg.inner_text())[:200])
            dlg.get_by_role("button", name="Create new link").click()
            page.wait_for_timeout(1000)
            log(
                "after-create",
                text=re.sub(r"\s+", " ", dlg.inner_text())[:400],
                buttons=buttons(page, "[role=dialog]"),
            )
            page.screenshot(path=str(SCRATCH / f"{rel}_links_created.png"))
            _, shares, _ = alice.call("GET", f"/api/v1/memos/{mid}/shares")
            log(
                "api-shares",
                count=len(shares.get("memoShares", [])),
                expire=[s.get("expireTime") for s in shares.get("memoShares", [])],
            )
            revoke = dlg.get_by_role(
                "button", name=re.compile("revoke|delete|remove", re.IGNORECASE)
            )
            log(
                "revoke-candidates",
                n=revoke.count(),
                names=[
                    revoke.nth(i).get_attribute("aria-label") or revoke.nth(i).inner_text()
                    for i in range(revoke.count())
                ],
            )
            if revoke.count():
                revoke.first.click()
                page.wait_for_timeout(800)
                log("after-revoke", text=re.sub(r"\s+", " ", page.inner_text("body"))[-300:])
                _, shares, _ = alice.call("GET", f"/api/v1/memos/{mid}/shares")
                log("api-shares-after", count=len(shares.get("memoShares", [])))
        if step == "menu":
            page.get_by_role("button").filter(
                has=page.locator("svg.lucide-ellipsis-vertical")
            ).first.click()
            page.wait_for_timeout(500)
            log("menu-items", items=buttons(page, "[role=menu]"))
        browser.close()
    out = HERE / f"observations_{rel}_ui_{step}.json"
    out.write_text(json.dumps(ROWS, indent=1), encoding="utf-8")
    Client(base)  # keep import used


if __name__ == "__main__":
    main()
