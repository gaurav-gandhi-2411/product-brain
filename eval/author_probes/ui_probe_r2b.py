"""R2 web UI walk, part two: admin instance settings, Spaces screens, composer.

Usage: ui_probe_r2b.py <scratch-dir>. Output: observations_r2_ui_b.json. Local pbq-r2-pub only.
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
    print(MASK(json.dumps(row))[:1500])


def text(page: Page, scope: str = "body", n: int = 700) -> str:
    return re.sub(r"\s+", " ", page.inner_text(scope))[:n]


def main() -> None:
    scratch = Path(sys.argv[1])
    base = f"http://localhost:{PORTS[('r2', 'pub')]}"
    sign_in(base, "alice")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "admin")
        page.goto(f"{base}/setting", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        log("admin-setting-nav", links=buttons(page))
        for section in ("System", "Memo", "Member"):
            loc = page.get_by_text(section, exact=True)
            if loc.count():
                loc.first.click()
                page.wait_for_timeout(1200)
                log(f"admin-{section}", text=text(page, "body", 1500))
                page.screenshot(path=str(scratch / f"r2_admin_{section}.png"))
        page.goto(f"{base}/setting", wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        page.get_by_text("Spaces", exact=True).first.click()
        page.wait_for_timeout(1200)
        log("admin-spaces", text=text(page), buttons=buttons(page))
        browser.close()
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "alice")
        page.goto(f"{base}/setting", wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        page.get_by_text("Spaces", exact=True).first.click()
        page.wait_for_timeout(1200)
        log("alice-spaces", text=text(page), buttons=buttons(page))
        page.screenshot(path=str(scratch / "r2_alice_spaces.png"))
        browser.close()
    (HERE / "observations_r2_ui_b.json").write_text(json.dumps(ROWS, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
