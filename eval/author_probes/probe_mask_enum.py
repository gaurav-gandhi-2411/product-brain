"""Raw PATCH and POST shapes for the update-mask and unknown-enum behaviour (R1).

Usage: probe_mask_enum.py r1. Output: observations_<rel>_mask_enum.json. Fresh pbq-r1-pub only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from common import Recorder, sign_in
from probe_live import PORTS

HERE = Path(__file__).parent


def main() -> None:
    rel = sys.argv[1]
    base = f"http://localhost:{PORTS[(rel, 'pub')]}"
    rec = Recorder(rel)
    alice = sign_in(base, "alice")

    def new(vis: str = "PROTECTED") -> str:
        return str(
            alice.call("POST", "/api/v1/memos", {"content": "orig", "visibility": vis})[1]["name"]
        )

    def raw(tag: str, method: str, path: str, body: Any) -> None:
        status, resp, _ = alice.call(method, path, body)
        view: Any = resp
        if status == 200 and isinstance(resp, dict):
            view = {k: resp.get(k) for k in ("content", "visibility", "pinned", "state")}
        rec.rec(
            tag,
            "pub",
            "alice",
            method,
            path.split("?")[0] + ("?" + path.split("?")[1] if "?" in path else ""),
            status,
            view if isinstance(view, str) else json.loads(json.dumps(view)),
            limit=300,
        )

    m = new()
    p = f"/api/v1/{m}"
    raw("M1-no-query-body-content", "PATCH", p, {"content": "A"})
    raw("M2-no-query-empty-body", "PATCH", p, {})
    raw("M3-query-content-body-content", "PATCH", p + "?updateMask=content", {"content": "B"})
    raw("M4-body-updateMask-field", "PATCH", p, {"content": "C", "updateMask": "content"})
    raw("M5-unknown-mask-only", "PATCH", p + "?updateMask=colour", {"content": "D"})
    raw("M6-query-content-empty-body", "PATCH", p + "?updateMask=content", {})
    raw("M7-no-query-body-visibility", "PATCH", p, {"visibility": "PUBLIC"})
    raw("M8-no-query-body-two-fields", "PATCH", p, {"content": "E", "pinned": True})
    raw("M9-empty-mask-value", "PATCH", p + "?updateMask=", {"content": "F"})
    raw("M10-camel-vs-snake", "PATCH", p + "?updateMask=createTime", {"content": "G"})
    raw("M11-no-query-no-body", "PATCH", p, None)
    raw("M12-no-query-body-name-only", "PATCH", p, {"name": m})
    m2 = new()
    q = f"/api/v1/{m2}"
    raw("E1-create-unknown-SPACE", "POST", "/api/v1/memos", {"content": "x", "visibility": "SPACE"})
    raw(
        "E2-create-unknown-SECRET",
        "POST",
        "/api/v1/memos",
        {"content": "x", "visibility": "SECRET"},
    )
    raw("E3-create-lowercase", "POST", "/api/v1/memos", {"content": "x", "visibility": "public"})
    raw("E4-create-number-2", "POST", "/api/v1/memos", {"content": "x", "visibility": 2})
    raw("E5-create-number-99", "POST", "/api/v1/memos", {"content": "x", "visibility": 99})
    raw("E6-create-unknown-field", "POST", "/api/v1/memos", {"content": "x", "colour": "red"})
    raw("E7-update-SECRET-mask", "PATCH", q + "?updateMask=visibility", {"visibility": "SECRET"})
    m3 = new()
    raw("E8-update-SECRET-nomask", "PATCH", f"/api/v1/{m3}", {"visibility": "SECRET"})
    m4 = new()
    raw(
        "E9-update-SPACE-mask",
        "PATCH",
        f"/api/v1/{m4}?updateMask=visibility",
        {"visibility": "SPACE"},
    )
    rec.save(str(HERE / f"observations_{rel}_mask_enum.json"))


if __name__ == "__main__":
    main()
