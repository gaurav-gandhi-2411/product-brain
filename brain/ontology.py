from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from brain.db import load_yaml

# best source type decides the base, rank is for the "what the app does" belief rule
TYPE_BASE = {"live": 0.95, "ui": 0.95, "test": 0.9, "code": 0.85, "docs": 0.7, "issue": 0.5}
# live is a query-time observation, ui is anything captured at build time (crawl, screenshots),
# so a fresh query beats an older crawl and the crawl beats the tests
RANK_DOES = ["live", "ui", "test", "code", "docs", "issue"]
MODE_SUFFIX = " in private mode"
BONUS = 0.05
CAP = 0.99


def source_type(source_id: str) -> str:
    """Map a source id prefix to a source type used for confidence and belief rules."""
    head = source_id.split(":", 1)[0]
    return {
        "live": "live", "ui": "ui", "test": "test", "code": "code", "doc": "docs",
        "issue": "issue", "pr": "issue",
        "correction": "live",  # a person's correction ranks with a fresh look at the app
    }[head]  # fmt: skip


def confidence(types: list[str]) -> float:
    """Base of the best type, plus 0.05 per other distinct agreeing type, capped at 0.99."""
    kinds = set(types)
    best = max(kinds, key=lambda t: TYPE_BASE[t])
    score = TYPE_BASE[best] + BONUS * (len(kinds) - 1)
    return round(min(score, CAP), 2)


@lru_cache(maxsize=1)
def predicates() -> dict[str, dict[str, Any]]:
    return load_yaml("predicates.yaml")


@lru_cache(maxsize=1)
def _aliases() -> dict[str, str]:
    out: dict[str, str] = {}
    for canon, names in load_yaml("entities.yaml").items():
        out[_clean(canon)] = canon
        for n in names:
            out[_clean(n)] = canon
    return out


def _clean(s: str) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip().strip("`'\"").strip().lower()
    s = re.sub(r"^(the|a|an) ", "", s)
    return s.rstrip(".").strip()


def norm_entity(s: str) -> str:
    """Lowercase, strip, drop a plural s, then map aliases to one canonical name.

    The private mode qualifier from the crawl rules is kept as a suffix on the mapped base.
    """
    c = _clean(s)
    if c.endswith(MODE_SUFFIX) and len(c) > len(MODE_SUFFIX):
        return norm_entity(c[: -len(MODE_SUFFIX)]) + MODE_SUFFIX
    al = _aliases()
    if c in al:
        return al[c]
    if len(c) > 3 and c.endswith("s") and c[:-1] in al:
        return al[c[:-1]]
    return c


def split_keyed(obj: str) -> tuple[str, str] | None:
    """'guest: yes' -> ('guest', 'yes'). Splits on the last colon so keys may hold colons."""
    if ":" not in obj:
        return None
    k, v = obj.rsplit(":", 1)
    return k.strip(), v.strip()


def norm_obj(pred: str, obj: str) -> str:
    shape = predicates()[pred]["shape"]
    if shape == "keyed":
        kv = split_keyed(obj)
        if kv:
            return f"{norm_entity(kv[0])}: {kv[1].lower()}"
    if predicates()[pred].get("bool"):
        return _clean(obj)
    return norm_entity(obj)


def fact_key(pred: str, subj: str, obj: str) -> tuple[str, str] | None:
    """Comparison key for conflicts, or None for set-shaped predicates."""
    if predicates()[pred].get("compare") is False:
        return None
    shape = predicates()[pred]["shape"]
    if shape == "single":
        return subj, pred
    if shape == "keyed":
        kv = split_keyed(obj)
        return (subj, f"{pred}|{kv[0]}") if kv else None
    return None


def fact_value(pred: str, obj: str) -> str:
    kv = split_keyed(obj) if predicates()[pred]["shape"] == "keyed" else None
    return kv[1] if kv else obj
