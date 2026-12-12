"""#6573: an attachment that only has an external link is served as 200 with an empty body."""

from __future__ import annotations

from common import BASES, Recorder, ensure_user


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        admin = ensure_user(base, None, "pbtadmin", "ADMIN")
        _, att, _ = admin.call(
            "POST",
            "/api/v1/attachments",
            {
                "filename": "ext.png",
                "type": "image/png",
                "externalLink": "https://example.com/x.png",
            },
        )
        status, body, hdrs = admin.call("GET", f"/file/{att['name']}/ext.png")
        rec.rec(
            f"obs-6573-{rel}",
            rel,
            "GET /file/attachments/<id>/ext.png for an external-link attachment",
            status,
            {"content_length": hdrs.get("Content-Length"), "body_chars": len(str(body))},
            note="200 with no bytes and no redirect is the bug",
        )
    rec.save()


if __name__ == "__main__":
    main()
