"""#6419: deleting a memo should delete its comments (behaviour from #3491)."""

from __future__ import annotations

from common import BASES, Recorder, ensure_user


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        admin = ensure_user(base, None, "pbtadmin", "ADMIN")
        _, parent, _ = admin.call(
            "POST", "/api/v1/memos", {"content": "p6419", "visibility": "PRIVATE"}
        )
        _, child, _ = admin.call("POST", f"/api/v1/{parent['name']}/comments", {"content": "c6419"})
        status, _, _ = admin.call("DELETE", f"/api/v1/{parent['name']}")
        rec.rec(f"obs-6419-{rel}-delete", rel, "DELETE parent memo that has one comment", status)
        status, body, _ = admin.call("GET", f"/api/v1/{child['name']}")
        shown = (
            {"content": body.get("content"), "parent": body.get("parent")}
            if status == 200
            else body
        )
        rec.rec(
            f"obs-6419-{rel}",
            rel,
            "GET the comment memo after its parent was deleted",
            status,
            shown,
            note="404 means the comment went with the parent; 200 means it survived unparented",
        )
    rec.save()


if __name__ == "__main__":
    main()
