"""Instance URL added later to an existing private instance (docker run --volumes-from).

Run by hand against pbq-r1-urltest (5276) and pbq-r2-urltest (5275), which reuse the volumes of the
private containers but start with MEMOS_INSTANCE_URL set. Output: observations_url_change.json.
"""

from __future__ import annotations

from pathlib import Path

from common import Client, Recorder, sign_in

HERE = Path(__file__).parent


def main() -> None:
    rec = Recorder("url_change")
    for rel, port in (("r1", 5276), ("r2", 5275)):
        base = f"http://localhost:{port}"
        anon = Client(base)
        alice = sign_in(base, "alice")
        _, mem, _ = alice.call(
            "POST", "/api/v1/memos", {"content": "url-change public memo", "visibility": "PUBLIC"}
        )
        status, body, _ = anon.call("GET", "/api/v1/instance/profile")
        rec.rec(
            "U01-profile",
            rel,
            "anon",
            "GET",
            "/api/v1/instance/profile",
            status,
            {"instanceUrl": body.get("instanceUrl"), "accessMode": body.get("accessMode")},
        )
        status, body, _ = anon.call("GET", f"/api/v1/{mem['name']}")
        rec.rec(
            "U01-anon-read-public-memo",
            rel,
            "anon",
            "GET",
            "/api/v1/memos/<id>",
            status,
            {"visibility": body.get("visibility")} if status == 200 else body,
        )
        status, body, _ = anon.call("GET", "/api/v1/memos?pageSize=5")
        rec.rec(
            "U01-anon-list",
            rel,
            "anon",
            "GET",
            "/api/v1/memos",
            status,
            {"count": len(body.get("memos", []))} if status == 200 else body,
        )
        status, text, _ = anon.call("GET", "/explore/rss.xml", raw=True)
        rec.rec("U01-anon-rss", rel, "anon", "GET", "/explore/rss.xml", status, text[:40].decode())
    rec.save(str(HERE / "observations_url_change.json"))


if __name__ == "__main__":
    main()
