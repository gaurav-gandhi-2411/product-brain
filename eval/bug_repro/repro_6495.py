"""#6495: OAuth discovery paths answer the SPA page with 200 instead of 404.

Reported on 0.31.0; run on both releases to see whether it is new.
"""

from __future__ import annotations

from common import BASES, Client, Recorder

PATHS = ["/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-protected-resource"]


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        for i, path in enumerate(PATHS):
            status, body, hdrs = Client(base).call("GET", path)
            rec.rec(
                f"obs-6495-{rel}" if i == 0 else f"obs-6495-{rel}-b",
                rel,
                f"GET {path}",
                status,
                {"content_type": hdrs.get("Content-Type"), "html": str(body).lstrip()[:15]},
            )
    rec.save()


if __name__ == "__main__":
    main()
