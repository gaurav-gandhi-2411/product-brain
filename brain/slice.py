from __future__ import annotations

from typing import Any

from brain.db import load_yaml


def _rename_pairs(release: str) -> list[tuple[str, str]]:
    """(r1 prefix, release prefix) pairs, longest r1 prefix first. Empty for R1."""
    if release == "R1":
        return []
    r = load_yaml("slice.yaml").get(release, {}).get("renames", {})
    return sorted(r.items(), key=lambda kv: -len(kv[0]))


def to_release(release: str, r1_path: str) -> str:
    """Name of an R1 path inside `release`."""
    for old, new in _rename_pairs(release):
        if r1_path.startswith(old):
            return new + r1_path[len(old) :]
    return r1_path


def to_canon(release: str, path: str) -> str:
    """Release-local path back to the R1 name. Paths that did not exist at R1 map to themselves."""
    pairs = sorted(_rename_pairs(release), key=lambda kv: -len(kv[1]))
    for old, new in pairs:
        if path.startswith(new):
            return old + path[len(new) :]
    return path


def _derive(release: str, kind: str) -> list[str]:
    cfg = load_yaml("slice.yaml")
    base: list[str] = cfg[kind]
    if release == "R1":
        return list(base)
    r2: dict[str, Any] = cfg[release]
    drop = set(r2.get(f"{kind}_drop", []))
    out = [to_release(release, p) for p in base if p not in drop]
    out += [p for p in r2.get(f"{kind}_add", []) if p not in out]
    return out


def code_paths(release: str) -> list[str]:
    return _derive(release, "code")


def test_paths(release: str) -> list[str]:
    return _derive(release, "tests")


def doc_pages(release: str) -> list[str]:
    return _derive(release, "docs")


def repo_docs(release: str) -> list[str]:
    """Maintainer docs from the upstream repo. R1 has none in the slice."""
    if release == "R1":
        return []
    return list(load_yaml("slice.yaml").get(release, {}).get("repo_docs", []))
