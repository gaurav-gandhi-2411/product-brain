"""R1 (0.30) admin settings screens: is there any access or visibility switch?

Usage: ui_probe_r1admin.py <scratch-dir>. Output: observations_r1_ui_admin.json. pbq-r1-pub only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from common import MASK, PORTS
from playwright.sync_api import sync_playwright
from ui_probe import buttons, login

HERE = Path(__file__).parent
ROWS: list[dict[str, Any]] = []


def log(tag: str, **fields: Any) -> None:
    row = {"tag": tag, **{k: MASK(v) if isinstance(v, str) else v for k, v in fields.items()}}
    ROWS.append(row)
    print(MASK(json.dumps(row))[:1800])


def main() -> None:
    scratch = Path(sys.argv[1])
    base = f"http://localhost:{PORTS[('r1', 'pub')]}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        login(page, base, "admin")
        page.goto(f"{base}/setting", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        log("nav", items=buttons(page))
        for section in ("System", "Memo", "Member", "Storage", "SSO"):
            loc = page.get_by_text(section, exact=True)
            if loc.count():
                loc.first.click()
                page.wait_for_timeout(1000)
                log(
                    f"section-{section}",
                    text=re.sub(r"\s+", " ", page.inner_text("body"))[260:1700],
                )
                page.screenshot(path=str(scratch / f"r1_admin_{section}.png"))
        browser.close()
    (HERE / "observations_r1_ui_admin.json").write_text(
        json.dumps(ROWS, indent=1), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
