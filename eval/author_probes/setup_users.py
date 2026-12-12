"""Create admin, alice and bob on all four pbq-* containers (idempotent)."""

from __future__ import annotations

from common import PORTS, ensure_user


def main() -> None:
    for (rel, mode), port in PORTS.items():
        base = f"http://localhost:{port}"
        admin = ensure_user(base, None, "admin", "ADMIN")
        ensure_user(base, admin, "alice", "USER")
        ensure_user(base, admin, "bob", "USER")
        print(rel, mode, "ok")


if __name__ == "__main__":
    main()
