from __future__ import annotations

import subprocess
from pathlib import Path

from brain.db import ROOT, load_yaml


def clone() -> str:
    return load_yaml("slice.yaml")["upstream_clone"]


def blob_shas(tag: str, paths: list[str]) -> dict[str, str]:
    """Blob shas come from the tree, so no blob download is needed."""
    out = subprocess.run(
        ["git", "-C", clone(), "ls-tree", tag, "--", *paths],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    res = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        res[path] = meta.split()[2]
    return res


def materialize(tag: str, release: str, paths: list[str]) -> dict[str, tuple[str, str]]:
    """Write slice files to data/raw/code_<release>/ and return {path: (blob_sha, text)}."""
    shas = blob_shas(tag, paths)
    missing = [p for p in paths if p not in shas]
    if missing:
        raise FileNotFoundError(f"not in {tag}: {missing}")
    res = {}
    for p in paths:
        dest = ROOT / "data" / "raw" / f"code_{release}" / p
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            blob = subprocess.run(
                ["git", "-C", clone(), "cat-file", "blob", shas[p]], check=True, capture_output=True
            ).stdout
            dest.write_bytes(blob)
        res[p] = (shas[p], Path(dest).read_text(encoding="utf-8"))
    return res
