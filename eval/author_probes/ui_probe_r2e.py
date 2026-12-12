"""R2 web UI walk, part five: switch space, composer visibility options with a Space active.

Usage: ui_probe_r2e.py <scratch-dir>. Needs the Space uispaceb (ui_probe_r2c.py).
Output: observations_r2_ui_e.json. Local pbq-r2-pub only.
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


def text(page: Page, scope: str = "body", n: int = 600) -> str:
    return re.sub(r"\s+", " ", page.inner_text(scope))[-n:]


def main() -> None:
    scratch = Path(sys.argv[1])
    base = f"http://localhost:{PORTS[('r2', 'pub')]}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "alice")
        page.goto(f"{base}/", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        page.get_by_role("button", name=re.compile("Switch space")).first.click()
        page.wait_for_timeout(600)
        log(
            "space-switcher",
            items=buttons(page, "[role=menu]") or buttons(page, "[role=dialog]"),
            text=text(page, "body", 300),
        )
        page.screenshot(path=str(scratch / "r2_switcher.png"))
        page.get_by_text("uispaceb").first.click()
        page.wait_for_timeout(1500)
        log(
            "after-switch",
            url=page.url,
            items=[b for b in buttons(page) if not re.match(r"20\d\d-", b)][:30],
        )
        vis = page.get_by_role("button", name=re.compile("^(Private|Protected|Public|Space)")).first
        log("visibility-button", label=vis.inner_text())
        vis.click()
        page.wait_for_timeout(600)
        log(
            "visibility-menu-in-space",
            items=buttons(page, "[role=menu]") or buttons(page, "[role=listbox]"),
        )
        page.screenshot(path=str(scratch / "r2_space_composer.png"))
        browser.close()
    (HERE / "observations_r2_ui_e.json").write_text(json.dumps(ROWS, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
