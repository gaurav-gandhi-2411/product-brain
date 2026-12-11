from __future__ import annotations

import re
from typing import Any

from brain.live.records import make_obs

SPACE_WORD = re.compile(r"\bspaces?\b", re.IGNORECASE)
# any control that would turn PUBLIC visibility off, however it is worded
NO_PUBLIC_CONTROL = re.compile(
    r"(disallow|disable|hide|block)\W+(\w+\W+){0,3}public", re.IGNORECASE
)


def file_obs(release: str, shots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What /file/ requests the browser made on each page, as observations."""
    out = []
    for s in shots:
        if not s.get("files"):
            continue
        bad = [f for f in s["files"] if not f.startswith("2")]
        status = int(bad[0].split()[0]) if bad else 200
        name = s["id"].rsplit(":", 1)[-1]
        out.append(make_obs(
            release=release, mode=s["mode"], actor=s["role"], label=f"ui_{name}_files",
            request=f"BROWSER {s['route']} file requests", status=status,
            body="; ".join(s["files"]), at=s["at"],
        ))  # fmt: skip
    return out


def derive_ui_probes(shots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for mode in ("pub", "priv"):
        ms = [s for s in shots if s["mode"] == mode and s["role"] in ("admin", "alice")]
        if not ms:
            continue
        ids = [s["id"] for s in ms]
        hit = [s["id"] for s in ms if SPACE_WORD.search(s["dom_text"])]
        out.append({"question": f"space ui in sidebar or settings ({mode})",
                    "sources": ids, "result": "found" if hit else "not_found"})  # fmt: skip
        sets = [s for s in ms if s["role"] == "admin" and "setting_" in s["id"]]
        hit = [s["id"] for s in sets if NO_PUBLIC_CONTROL.search(s["dom_text"])]
        out.append({"question": f"admin setting to disable public visibility ({mode})",
                    "sources": [s["id"] for s in sets],
                    "result": "found" if hit else "not_found"})  # fmt: skip
        dlg = [s for s in ms if s["id"].endswith("share_image_dialog")]
        if dlg:
            ok = "download png" in dlg[0]["dom_text"].lower()
            out.append({"question": f"share as image export ({mode})",
                        "sources": [dlg[0]["id"]],
                        "result": "found" if ok else "not_found"})  # fmt: skip
    return out
