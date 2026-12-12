"""#6605: Spaces do not exist at R1, so a Space-dropdown bug cannot have been there."""

from __future__ import annotations

from common import BASES, Recorder, ensure_user


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        admin = ensure_user(base, None, "pbtadmin", "ADMIN")
        status, body, _ = admin.call("GET", "/api/v1/spaces")
        rec.rec(
            f"obs-6605-{rel}",
            rel,
            "GET /api/v1/spaces",
            status,
            body,
            note="404 means the feature is absent at that release",
        )
    rec.save()


if __name__ == "__main__":
    main()
