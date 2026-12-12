"""#6720: memo export fails when an attachment has the media type `image/*`.

Export did not exist at R1, so the interesting run is R2. A second user with one ordinary memo is
the control: its export must succeed, the admin's (with the wildcard attachment) must not.
"""

from __future__ import annotations

import base64

from common import BASES, Recorder, ensure_user


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        admin = ensure_user(base, None, "pbtadmin", "ADMIN")
        ctl = ensure_user(base, admin, "pbtctl", "USER")
        ctl.call("POST", "/api/v1/memos", {"content": "plain", "visibility": "PRIVATE"})
        status, body, hdrs = ctl.call("GET", "/api/v1/users/pbtctl:exportMemos")
        rec.rec(
            f"obs-6720-{rel}-control",
            rel,
            "GET /api/v1/users/pbtctl:exportMemos (ordinary memo)",
            status,
            {"content_type": hdrs.get("Content-Type"), "body": str(body)[:60]},
        )
        content = base64.b64encode(b"x").decode()
        _, att, _ = admin.call(
            "POST",
            "/api/v1/attachments",
            {"filename": "w.bin", "type": "image/*", "content": content},
        )
        admin.call(
            "POST",
            "/api/v1/memos",
            {"content": "wild", "visibility": "PRIVATE", "attachments": [{"name": att["name"]}]},
        )
        status, body, _ = admin.call("GET", "/api/v1/users/pbtadmin:exportMemos")
        rec.rec(
            f"obs-6720-{rel}",
            rel,
            "GET /api/v1/users/pbtadmin:exportMemos (image/* attachment)",
            status,
            body,
            note="at R1 the path is read as a user lookup, so export is absent there",
        )
    rec.save()


if __name__ == "__main__":
    main()
