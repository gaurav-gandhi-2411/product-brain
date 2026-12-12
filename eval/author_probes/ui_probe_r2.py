"""R2 (0.31) web UI walk: share menu, instance settings, Spaces, composer.

Usage: ui_probe_r2.py <scratch-dir>. Output: observations_r2_ui.json. Local pbq-r2-pub only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from common import MASK, PORTS, sign_in
from playwright.sync_api import Page, sync_playwright
from ui_probe import buttons, login

HERE = Path(__file__).parent
ROWS: list[dict[str, Any]] = []


def log(tag: str, **fields: Any) -> None:
    row = {"tag": tag, **{k: MASK(v) if isinstance(v, str) else v for k, v in fields.items()}}
    ROWS.append(row)
    print(MASK(json.dumps(row))[:900])


def text(page: Page, scope: str = "body", n: int = 500) -> str:
    return re.sub(r"\s+", " ", page.inner_text(scope))[:n]


def main() -> None:
    scratch = Path(sys.argv[1])
    base = f"http://localhost:{PORTS[('r2', 'pub')]}"
    alice = sign_in(base, "alice")
    _, memo, _ = alice.call(
        "POST", "/api/v1/memos", {"content": "UI r2 probe #uir2", "visibility": "PRIVATE"}
    )
    mid = str(memo["name"]).split("/")[-1]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "alice")
        page.goto(f"{base}/memos/{mid}", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        page.get_by_role("button", name="Share", exact=True).click()
        page.wait_for_timeout(500)
        log("share-menu", items=buttons(page, "[role=menu]"))
        page.get_by_role("menuitem", name="Manage share links").click()
        page.wait_for_timeout(700)
        dlg = page.locator("[role=dialog]")
        log(
            "share-dialog", text=text(page, "[role=dialog]"), buttons=buttons(page, "[role=dialog]")
        )
        dlg.get_by_role("combobox").first.click()
        page.wait_for_timeout(300)
        log(
            "expiry-options",
            items=[t.strip() for t in page.locator("[role=option]").all_inner_texts()],
        )
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        dlg.get_by_role("button", name="Create new link").click()
        page.wait_for_timeout(900)
        log(
            "after-create", text=text(page, "[role=dialog]"), buttons=buttons(page, "[role=dialog]")
        )
        dlg.get_by_role("button", name=re.compile("Revoke")).first.click()
        page.wait_for_timeout(700)
        log("after-revoke", text=text(page, "body", 2000)[-200:])
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Share", exact=True).click()
        page.get_by_role("menuitem", name="Share as image").click()
        page.wait_for_timeout(1500)
        log(
            "image-dialog", text=text(page, "[role=dialog]"), buttons=buttons(page, "[role=dialog]")
        )
        page.keyboard.press("Escape")
        # Space switcher, composer visibility
        page.goto(f"{base}/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        log("home-buttons", items=buttons(page))
        page.goto(f"{base}/setting", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        log("setting-alice", links=buttons(page), text=text(page))
        page.screenshot(path=str(scratch / "r2_setting_alice.png"))
        browser.close()
    (HERE / "observations_r2_ui.json").write_text(json.dumps(ROWS, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
