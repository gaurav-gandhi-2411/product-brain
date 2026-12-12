"""R2 web UI walk, part three: create a Space, invite, accept, composer, remove a member.

Usage: ui_probe_r2c.py <scratch-dir> <suffix>. Output: observations_r2_ui_c.json.
Local pbq-r2-pub only; the Space name carries the suffix so reruns do not collide.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from common import MASK, PORTS
from playwright.sync_api import Page, sync_playwright
from ui_probe import buttons, login

HERE = Path(__file__).parent
ROWS: list[dict[str, Any]] = []


def log(tag: str, **fields: Any) -> None:
    row = {"tag": tag, **{k: MASK(v) if isinstance(v, str) else v for k, v in fields.items()}}
    ROWS.append(row)
    print(MASK(json.dumps(row))[:1600])


def text(page: Page, scope: str = "body", n: int = 900) -> str:
    return re.sub(r"\s+", " ", page.inner_text(scope))[-n:]


def open_spaces(page: Page, base: str) -> None:
    page.goto(f"{base}/setting", wait_until="domcontentloaded")
    page.wait_for_timeout(1500)
    page.get_by_text("Spaces", exact=True).first.click()
    page.wait_for_timeout(1000)


def main() -> None:
    scratch, suffix = Path(sys.argv[1]), sys.argv[2]
    base = f"http://localhost:{PORTS[('r2', 'pub')]}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "alice")
        open_spaces(page, base)
        page.get_by_role("button", name="Create space").first.click()
        page.wait_for_timeout(700)
        dlg = page.locator("[role=dialog]")
        log(
            "create-dialog",
            text=text(page, "[role=dialog]"),
            buttons=buttons(page, "[role=dialog]"),
        )
        fields = dlg.locator("input, textarea")
        log(
            "create-fields",
            n=fields.count(),
            placeholders=[
                fields.nth(i).get_attribute("placeholder") for i in range(fields.count())
            ],
        )
        fields.first.fill(f"uispace{suffix}")
        dlg.get_by_role("button", name=re.compile("Create")).last.click()
        page.wait_for_timeout(1500)
        log("after-create", text=text(page), buttons=buttons(page))
        page.screenshot(path=str(scratch / "r2_space_created.png"))
        # open the new space's management view
        page.get_by_text(f"uispace{suffix}").first.click()
        page.wait_for_timeout(1200)
        log("space-view", text=text(page), buttons=buttons(page))
        page.screenshot(path=str(scratch / "r2_space_view.png"))
        page.get_by_role("tab", name=re.compile("Members")).or_(
            page.get_by_text(re.compile("^Members"))
        ).first.click()
        page.wait_for_timeout(1000)
        log("members-tab", text=text(page), buttons=buttons(page))
        page.screenshot(path=str(scratch / "r2_space_members.png"))
        inv = page.get_by_role("button", name=re.compile("Invite|Add member", re.IGNORECASE))
        log("invite-buttons", n=inv.count())
        if inv.count():
            inv.first.click()
            page.wait_for_timeout(700)
            dlg = page.locator("[role=dialog]")
            log(
                "invite-dialog",
                text=text(page, "[role=dialog]"),
                buttons=buttons(page, "[role=dialog]"),
            )
            box = dlg.locator("input").first
            box.fill("bob")
            page.wait_for_timeout(800)
            log(
                "invite-typed",
                text=text(page, "[role=dialog]"),
                buttons=buttons(page, "[role=dialog]"),
            )
            page.screenshot(path=str(scratch / "r2_space_invite.png"))
            page.keyboard.press("Escape")
        browser.close()
    (HERE / "observations_r2_ui_c.json").write_text(json.dumps(ROWS, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
