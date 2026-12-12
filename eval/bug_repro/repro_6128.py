"""#6128: a shared memo's inline image thumbnails get 401 for anonymous viewers.

The client builds the thumbnail URL without the share token (R1 web code). This repro shows the
server side of that: the same thumbnail is 401 without the token and 200 with it, so a URL that
omits the token cannot load.
"""

from __future__ import annotations

import base64

from common import BASES, Client, Recorder, ensure_user

# 1x1 PNG, enough for the server to treat it as an image
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        admin = ensure_user(base, None, "pbtadmin", "ADMIN")
        content = base64.b64encode(base64.b64decode(PNG)).decode()
        _, att, _ = admin.call(
            "POST",
            "/api/v1/attachments",
            {"filename": "p.png", "type": "image/png", "content": content},
        )
        _, memo, _ = admin.call(
            "POST",
            "/api/v1/memos",
            {"content": "shared", "visibility": "PRIVATE", "attachments": [{"name": att["name"]}]},
        )
        _, share, _ = admin.call("POST", f"/api/v1/{memo['name']}/shares", {})
        token = share["name"].rsplit("/", 1)[-1]
        anon = Client(base)
        base_path = f"/file/{att['name']}/p.png?thumbnail=true"
        status, body, _ = anon.call("GET", base_path)
        rec.rec(
            f"obs-6128-{rel}-notoken",
            rel,
            f"anonymous GET {base_path} (no share token)",
            status,
            body,
        )
        status, _, hdrs = anon.call("GET", f"{base_path}&share_token={token}")
        rec.rec(
            f"obs-6128-{rel}",
            rel,
            f"anonymous GET {base_path}&share_token=<token>",
            status,
            {"content_type": hdrs.get("Content-Type")},
        )
    rec.save()


if __name__ == "__main__":
    main()
