import uuid

import pytest
from playwright.sync_api import sync_playwright

from brain.live import sandbox
from brain.live.api import call


@pytest.fixture(scope="module")
def app():
    """A fresh container for the release under test; removed when the module is done."""
    sb = sandbox.acquire("R2", "pub", "testgen")
    try:
        yield {"base": sb.base, "tokens": dict(sb.tokens)}  # tokens: admin, alice, bob, carol
    finally:
        sandbox.release_sandbox(sb)


def test_share_link_lifecycle(app):
    base = app["base"]
    alice = app["tokens"]["alice"]
    marker = "share lifecycle note " + uuid.uuid4().hex[:10]

    # 1. alice creates a private memo
    r = call(base, "POST", "/api/v1/memos", token=alice,
             body={"content": marker, "visibility": "PRIVATE"})
    assert r.status == 200
    memo_name = r.json()["name"]  # memos/<id>
    memo_id = memo_name.split("/")[-1]

    # 2. alice creates a share link
    r = call(base, "POST", f"/api/v1/memos/{memo_id}/shares", token=alice, body={})
    assert r.status == 200
    share_name = r.json()["name"]  # memos/<id>/shares/<share-token>
    share_token = share_name.split("/")[-1]
    assert share_token

    # 3. guest opens the share through the API
    r = call(base, "GET", f"/api/v1/shares/{share_token}/memo", token=None)
    assert r.status == 200
    assert r.json()["content"] == marker

    share_url = f"{base}/memos/shares/{share_token}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            # 4. guest sees the memo text in the browser
            ctx = browser.new_context()
            page = ctx.new_page()
            page.goto(share_url, wait_until="networkidle")
            page.get_by_text(marker).first.wait_for(state="visible", timeout=15000)

            # 5. alice revokes the share link
            r = call(base, "DELETE", f"/api/v1/memos/{memo_id}/shares/{share_token}",
                     token=alice)
            assert r.status == 200

            # 6. API returns 404 for the dead link
            r = call(base, "GET", f"/api/v1/shares/{share_token}/memo", token=None)
            assert r.status == 404

            # browser no longer shows the memo text
            ctx2 = browser.new_context()
            page2 = ctx2.new_page()
            page2.goto(share_url, wait_until="networkidle")
            assert marker not in page2.content()
            assert page2.get_by_text(marker).count() == 0
        finally:
            browser.close()
