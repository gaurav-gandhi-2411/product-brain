from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from brain.ingest.docs import slug

DOCS_PREFIX = "content/docs/"
_CODE = re.compile(r"^code:(?P<rel>[^:]+):(?P<path>.+?)(?:@[0-9a-f]{4,40})?(?:#(?P<sym>.*))?$")
_DOC = re.compile(r"^doc:(?P<rel>[^:]+):(?P<path>[^#]+)(?:#(?P<slug>.*))?$")
_DEDUP = re.compile(r"-\d+$")
_NUM = re.compile(r"^(?P<type>issue|pr):(?:(?P<rel>R\d+):)?#(?P<n>\d+)$")


@dataclass(frozen=True)
class Locator:
    """A gold pointer written from raw sources, not from brain ids."""

    type: str
    release: str | None = None
    path: str | None = None
    heading: str | None = None
    symbol: str | None = None
    number: int | None = None

    @property
    def resolvable(self) -> bool:
        """app locators describe an observed request; no brain id stands for them."""
        return self.type in ("doc", "code", "pr", "issue")


def parse(d: dict[str, Any]) -> Locator:
    num = d.get("number")
    return Locator(
        type=str(d["type"]), release=d.get("release"), path=d.get("path"),
        heading=d.get("heading"), symbol=d.get("symbol"),
        number=int(num) if num is not None else None,
    )  # fmt: skip


def _doc_match(loc: Locator, sid: str) -> bool:
    m = _DOC.match(sid)
    if not m or (loc.release and m["rel"] != loc.release) or not loc.path:
        return False
    want = loc.path.removeprefix(DOCS_PREFIX)
    if m["path"] != want:
        return False
    if not loc.heading:
        return True
    have, s = m["slug"] or "", slug(loc.heading)
    # the ingest suffixes a repeated heading with -2, -3
    return have == s or (have.startswith(s) and bool(_DEDUP.fullmatch(have[len(s) :])))


def _code_match(loc: Locator, sid: str) -> bool:
    if sid.startswith("doc:"):
        # the maintainers' repo docs (docs/design/*.md, CHANGELOG.md) are located as code paths
        # in the questions but stored as doc sources
        m = _DOC.match(sid)
        return bool(m) and (not loc.release or m["rel"] == loc.release) and m["path"] == loc.path
    m = _CODE.match(sid)
    if not m or (loc.release and m["rel"] != loc.release) or m["path"] != loc.path:
        return False
    if not loc.symbol:
        return True
    have = m["sym"] or ""
    # a Go method is stored as Receiver.method, a locator may name either half
    return (
        have == loc.symbol or have.endswith("." + loc.symbol) or have.startswith(loc.symbol + ".")
    )


def matches(loc: Locator, sid: str) -> bool:
    """True when brain source id `sid` is something this locator points at."""
    if loc.type == "doc":
        return _doc_match(loc, sid)
    if loc.type == "code":
        return _code_match(loc, sid)
    if loc.type in ("pr", "issue"):
        # a number that already had an R1 node is stored again as issue:R2:#N
        m = _NUM.match(sid)
        return (
            bool(m)
            and m["type"] == loc.type
            and int(m["n"]) == loc.number
            and (not loc.release or not m["rel"] or m["rel"] == loc.release)
        )
    return False


def resolve(loc: Locator, ids: list[str]) -> list[str]:
    return [i for i in ids if matches(loc, i)]


def split_gold(gold: list[dict[str, Any]]) -> tuple[list[Locator], int]:
    """(id-resolvable locators, count of app locators judged later from the answer content)."""
    locs = [parse(g) for g in gold]
    return [x for x in locs if x.resolvable], sum(not x.resolvable for x in locs)


def locator_recall(gold: list[dict[str, Any]], got: list[str]) -> float | None:
    """Share of resolvable locators matched by at least one id in `got`; None if none resolve."""
    locs, _ = split_gold(gold)
    if not locs:
        return None
    return sum(bool(resolve(x, got)) for x in locs) / len(locs)
