"""#6399: a YouTube watch URL should produce a link-preview image.

R1 builds the thumbnail from img.youtube.com without reading the page; R2 reads the page and
stops before the metadata. Needs outbound network from the containers.
"""

from __future__ import annotations

from urllib.parse import quote

from common import BASES, Recorder, ensure_user

URL = "https://www.youtube.com/watch?v=iFmphiZhIKA"


def main() -> None:
    rec = Recorder()
    for rel, base in BASES.items():
        admin = ensure_user(base, None, "pbtadmin", "ADMIN")
        status, body, _ = admin.call(
            "GET", f"/api/v1/memos/-/linkMetadata?url={quote(URL, safe='')}"
        )
        rec.rec(
            f"obs-6399-{rel}",
            rel,
            "GET /api/v1/memos/-/linkMetadata for a YouTube watch URL",
            status,
            {k: body.get(k) for k in ("title", "image")} if status == 200 else body,
            note="an empty image means no preview card",
        )
    rec.save()


if __name__ == "__main__":
    main()
