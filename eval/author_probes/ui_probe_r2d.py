"""R2 web UI walk, part four: accept an invitation, remove a member, composer visibility.

Usage: ui_probe_r2d.py <scratch-dir>. Needs a Space titled uispaceb created by ui_probe_r2c.py.
Output: observations_r2_ui_d.json. Local pbq-r2-pub only.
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
    print(MASK(json.dumps(row))[:1600])


def text(page: Page, scope: str = "body", n: int = 900) -> str:
    return re.sub(r"\s+", " ", page.inner_text(scope))[-n:]


def open_spaces(page: Page, base: str) -> None:
    page.goto(f"{base}/setting", wait_until="domcontentloaded")
    page.wait_for_timeout(1500)
    page.get_by_text("Spaces", exact=True).first.click()
    page.wait_for_timeout(1000)


def main() -> None:
    scratch = Path(sys.argv[1])
    base = f"http://localhost:{PORTS[('r2', 'pub')]}"
    alice = sign_in(base, "alice")
    _, spaces, _ = alice.call("GET", "/api/v1/spaces")
    sp = next(s for s in spaces["spaces"] if s.get("title") == "uispaceb" or s["name"])
    for s in spaces["spaces"]:
        if "uispaceb" in json.dumps(s):
            sp = s
    st, _inv, _ = alice.call(
        "POST", f"/api/v1/{sp['name']}/invitations", {"invitee": "users/bob", "role": "USER"}
    )
    log("api-invite", status=st)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "bob")
        open_spaces(page, base)
        log("bob-spaces", text=text(page), buttons=buttons(page))
        page.screenshot(path=str(scratch / "r2_bob_invitation.png"))
        acc = page.get_by_role("button", name=re.compile("Accept", re.IGNORECASE))
        log("accept-buttons", n=acc.count())
        if acc.count():
            acc.first.click()
            page.wait_for_timeout(1200)
            log("bob-after-accept", text=text(page))
        browser.close()
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "alice")
        open_spaces(page, base)
        page.get_by_text("uispaceb").first.click()
        page.wait_for_timeout(1000)
        page.get_by_text(re.compile("^Members")).first.click()
        page.wait_for_timeout(1000)
        log("members-after-accept", text=text(page), buttons=buttons(page))
        row = page.get_by_text("@bob").first
        row.hover()
        more = page.get_by_role("button", name=re.compile("More|Actions|Remove", re.IGNORECASE))
        log(
            "member-actions",
            n=more.count(),
            names=[
                more.nth(i).get_attribute("aria-label") or more.nth(i).inner_text()
                for i in range(min(more.count(), 6))
            ],
        )
        page.screenshot(path=str(scratch / "r2_members_row.png"))
        # composer
        page.goto(f"{base}/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        log(
            "composer-buttons", items=[b for b in buttons(page) if not re.match(r"20\d\d-", b)][:40]
        )
        page.get_by_role("button", name="Private").first.click()
        page.wait_for_timeout(600)
        log(
            "visibility-menu",
            items=buttons(page, "[role=menu]") or buttons(page, "[role=listbox]"),
            text=text(page, "body", 300),
        )
        page.screenshot(path=str(scratch / "r2_composer_visibility.png"))
        browser.close()
    (HERE / "observations_r2_ui_d.json").write_text(json.dumps(ROWS, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
