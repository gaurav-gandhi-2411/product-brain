"""Entity-anchored retrieval: a deterministic step that runs before the planner.

Why: the diagnosis found retrieval misses and incomplete answers. The planner picks keyword
queries, so a fact about an entity the question names can stay unseen. This step finds the
canonical entities the question talks about and hands their facts to the agent up front.

Entity matching (no model; the vocabulary is config/entities.yaml, canonical names and aliases):
- Tokens: lower-case letters and digits, a trailing plural "s" dropped on words longer than 3
  characters (not "ss").
- Exact: the token sequence of a name or alias occurs contiguously in the question tokens (stop
  words kept). Score 1.0. An exact match inside the span of a longer exact match is dropped.
- Fuzzy: only for names and aliases with at least 2 content tokens (stop words removed). Token-set
  Jaccard between the name's content tokens and every window of the question's content tokens of
  length n and n+1 (n = number of content tokens of the name). Match when Jaccard >= 0.6 and at
  least 2 tokens are shared. Score = the Jaccard. One word fuzzy matches are not made.
- Ranking: exact before fuzzy, then more tokens, then score, then yaml order. At most 5 entities.

Release: a question that names exactly one release (0.30, R1, old release / 0.31, R2, new release)
and that release is in scope is anchored to it alone; otherwise to every release in scope.

Evidence pulled per release (the Retriever applies the same validity rule as the graph route:
valid_from <= release <= valid_to, memory facts hidden under --no-memory):
1. facts whose subject is the entity (also "<entity> in private mode"), by confidence, at most 10
   per entity; 2. facts whose object is the entity, at most 3; 3. one hop: facts whose subject is
   the object of one of the top 3 facts of step 1, at most 2 per such object. At most 24 facts per
   release. With --no-graph this step adds no facts.
4. A text search (the Retriever's `text` route) over the entity names and their first 3 aliases,
   the first 2 hits per source kind, at most 10 per release.

Merge: these hits are added to the hit pool before round 1 under the usual key, so a hit the
planner finds again is not counted twice. The answer prompt is unchanged. The packer keeps its
order (facts by confidence, then procedures, then evidence) and its token budget (BUDGET_ANSWER),
so extra items can only displace lower ranked ones. Planner rounds 2 and 3 see them in the view.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from brain import db
from brain.retrieve import _STOP, Hit, Retriever

if TYPE_CHECKING:
    from collections.abc import Sequence

FUZZY_JACCARD = 0.6
FUZZY_MIN_SHARED = 2
MAX_ENTITIES = 5
FACTS_PER_ENTITY = 10
FACTS_AS_OBJECT = 3
HOP_SEEDS = 3
HOP_PER_SEED = 2
FACTS_PER_RELEASE = 24
TEXT_PER_KIND = 2
TEXT_PER_RELEASE = 10
ALIASES_IN_QUERY = 3
MODE_SUFFIX = " in private mode"

_R1 = re.compile(r"\b(0\.30|r1|old (release|version))\b", re.IGNORECASE)
_R2 = re.compile(r"\b(0\.31|r2|new (release|version))\b", re.IGNORECASE)


@dataclass(frozen=True)
class EntityMatch:
    name: str
    via: str  # the alias or name that matched
    kind: str  # exact | fuzzy
    score: float


@dataclass
class AnchorResult:
    entities: list[EntityMatch] = field(default_factory=list)
    releases: list[str] = field(default_factory=list)
    hits: list[Hit] = field(default_factory=list)


def tokens(s: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", s.lower()):
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def _content(toks: Sequence[str]) -> list[str]:
    return [t for t in toks if t not in _STOP]


@lru_cache(maxsize=1)
def _vocab() -> tuple[tuple[str, str, tuple[str, ...]], ...]:
    """(canonical, surface form, tokens) for every name and alias, in yaml order."""
    out: list[tuple[str, str, tuple[str, ...]]] = []
    for name, aliases in db.load_yaml("entities.yaml").items():
        for form in [name, *(aliases or [])]:
            t = tuple(tokens(str(form)))
            if t:
                out.append((str(name), str(form), t))
    return tuple(out)


def _find(hay: Sequence[str], needle: Sequence[str]) -> int:
    n = len(needle)
    for i in range(len(hay) - n + 1):
        if tuple(hay[i : i + n]) == tuple(needle):
            return i
    return -1


def match_entities(question: str) -> list[EntityMatch]:
    q = tokens(question)
    qc = _content(q)
    exact: dict[str, tuple[int, int, EntityMatch]] = {}  # name -> (span start, end, match)
    for name, form, t in _vocab():
        i = _find(q, t)
        if i >= 0:
            cur = exact.get(name)
            if cur is None or len(t) > cur[1] - cur[0]:
                exact[name] = (i, i + len(t), EntityMatch(name, form, "exact", 1.0))
    # drop an exact match whose span lies inside a longer exact span of another entity
    spans = {n: (a, b) for n, (a, b, _) in exact.items()}
    for n, (a, b) in spans.items():
        if any(m != n and ma <= a and b <= mb and (mb - ma) > (b - a)
               for m, (ma, mb) in spans.items()):  # fmt: skip
            del exact[n]
    found: dict[str, EntityMatch] = {n: m for n, (_, _, m) in exact.items()}
    for name, form, t in _vocab():
        if name in found:
            continue
        a = set(_content(t))
        if len(a) < FUZZY_MIN_SHARED:
            continue
        best = 0.0
        for size in (len(a), len(a) + 1):
            for i in range(len(qc) - size + 1):
                w = set(qc[i : i + size])
                shared = len(a & w)
                if shared < FUZZY_MIN_SHARED:
                    continue
                best = max(best, shared / len(a | w))
        if best >= FUZZY_JACCARD:
            cur = found.get(name)
            if cur is None or best > cur.score:
                found[name] = EntityMatch(name, form, "fuzzy", round(best, 3))
    order = {n: k for k, n in enumerate(dict.fromkeys(n for n, _, _ in _vocab()))}
    ntok = {n: max(len(t) for m, _, t in _vocab() if m == n) for n in found}
    ranked = sorted(found.values(),
                    key=lambda m: (m.kind != "exact", -ntok[m.name], -m.score, order[m.name]))  # fmt: skip
    return ranked[:MAX_ENTITIES]


def release_scope(question: str, releases: list[str]) -> list[str]:
    r1, r2 = bool(_R1.search(question)), bool(_R2.search(question))
    if r1 != r2:
        one = "R1" if r1 else "R2"
        if one in releases:
            return [one]
    return list(releases)


def _facts_for(r: Retriever, ents: list[EntityMatch], rel: str) -> list[Hit]:
    cols = "id, subj, pred, obj, confidence, valid_from, valid_to, status, created_by"
    seen: set[int] = set()
    out: list[Hit] = []

    def take(rows: list[tuple[Any, ...]], limit: int, hop: int) -> list[tuple[Any, ...]]:
        kept: list[tuple[Any, ...]] = []
        for row in rows:
            if len(out) >= FACTS_PER_RELEASE or len(kept) >= limit:
                break
            if row[0] in seen or not r._fact_allowed(row, rel):
                continue
            seen.add(row[0])
            kept.append(row)
            out.append(r._fact_hit(row, rel, hop, 0.0))
        return kept

    for e in ents:
        rows = r.con.execute(
            f"SELECT {cols} FROM fact WHERE subj IN (?, ?) ORDER BY confidence DESC, id",
            (e.name, e.name + MODE_SUFFIX),
        ).fetchall()  # fmt: skip
        top = take(rows, FACTS_PER_ENTITY, 0)
        rows = r.con.execute(
            f"SELECT {cols} FROM fact WHERE obj = ? ORDER BY confidence DESC, id", (e.name,)
        ).fetchall()  # fmt: skip
        take(rows, FACTS_AS_OBJECT, 0)
        for seed in top[:HOP_SEEDS]:
            rows = r.con.execute(
                f"SELECT {cols} FROM fact WHERE subj = ? ORDER BY confidence DESC, id",
                (seed[3],),
            ).fetchall()  # fmt: skip
            take(rows, HOP_PER_SEED, 1)
    return out


def anchor_hits(
    r: Retriever, question: str, releases: list[str], graph: bool = True
) -> AnchorResult:
    ents = match_entities(question)
    rels = release_scope(question, releases)
    res = AnchorResult(ents, rels)
    if not ents:
        return res
    if graph:
        for rel in rels:
            res.hits += _facts_for(r, ents, rel)
    words: list[str] = []
    forms = {n: [f for m, f, _ in _vocab() if m == n and f != n] for n in (e.name for e in ents)}
    for e in ents:
        words += [e.name, *forms[e.name][:ALIASES_IN_QUERY]]
    try:
        text = r.text(" ".join(words), rels)
    except Exception:  # noqa: BLE001 - the anchor must never stop a question
        text = []
    per_kind: dict[tuple[str, str], int] = {}
    per_rel: dict[str, int] = {}
    for h in text:
        k = (h.release, h.kind)
        if per_kind.get(k, 0) >= TEXT_PER_KIND or per_rel.get(h.release, 0) >= TEXT_PER_RELEASE:
            continue
        per_kind[k] = per_kind.get(k, 0) + 1
        per_rel[h.release] = per_rel.get(h.release, 0) + 1
        res.hits.append(h)
    return res
