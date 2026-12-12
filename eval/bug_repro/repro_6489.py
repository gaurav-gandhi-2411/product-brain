"""#6489: the anonymous instance profile discloses the admin's username (even when private)."""

from __future__ import annotations

from common import BASES, Client, Recorder, ensure_user


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        ensure_user(base, None, "pbtadmin", "ADMIN")
        status, body, _ = Client(base).call("GET", "/api/v1/instance/profile")
        admin = (body.get("admin") or {}) if status == 200 else {}
        rec.rec(
            f"obs-6489-{rel}",
            rel,
            "anonymous GET /api/v1/instance/profile",
            status,
            {"version": body.get("version"), "admin_username": admin.get("username")},
            note="a non-empty admin_username is the disclosure",
        )
    rec.save()


if __name__ == "__main__":
    main()
