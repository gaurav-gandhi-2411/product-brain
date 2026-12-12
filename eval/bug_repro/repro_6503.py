"""#6503: REST auth errors are sent as text/plain, so JSON clients cannot parse them."""

from __future__ import annotations

from common import BASES, Client, Recorder, ensure_user


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        ensure_user(base, None, "pbtadmin", "ADMIN")
        status, body, hdrs = Client(base).call("GET", "/api/v1/memos")
        rec.rec(
            f"obs-6503-{rel}",
            rel,
            "anonymous GET /api/v1/memos on a private instance",
            status,
            {"content_type": hdrs.get("Content-Type"), "body": body},
            note="text/plain on a JSON error body is the bug",
        )
    rec.save()


if __name__ == "__main__":
    main()
