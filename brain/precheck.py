"""Deterministic literal pre-check for claim scoring (method v3).

A gold claim that names a hard literal is scored by matching those literals against the answer
text, without asking a judge. Rule, fixed before it was run on any answer:

Literals a claim can carry
- status: an HTTP status code from a fixed list (200 201 204 301 302 400 401 403 404 405 409 410
  422 429 500 502 503); other 3-digit numbers are counts, not statuses
- enum: PUBLIC, PROTECTED, PRIVATE written in capitals
- release: 0.30, 0.31, R1, R2
- path: an endpoint path such as /api/v1/memos/<id>/shares (a placeholder like <id>, {id} or
  :id matches any one path segment)
- name: a setting or field name: text in backticks, an ALL_CAPS name with an underscore
  (MEMOS_INSTANCE_URL), or camelCase / CamelCase (expireTime, MemoService)

Which claims are pre-checked. A claim is pre-checked only when it has at least one literal that
is not a release (a release alone says nothing about the claim: "On 0.30 ..." opens most of
them). Release literals of such a claim must also appear.

Verdict. Matching is normalised: case-insensitive, status codes and enums on word boundaries,
names compared without case or `_`, `-`, `.`, paths segment by segment.
- some literal of the claim is absent from the answer: "no"
- all literals appear: "yes"
- negation (see below) makes the claim "unsure": no verdict, the claim goes to the judges.

Negation. A cue is not, no, never, n't, cannot, without, nor, neither, instead of, rather than,
except, unlike, but not. The claim is unsure when a cue stands within 3 words before one of its
literals in the claim itself ("not 200"). When all literals appear the claim is also unsure if a
cue stands within 3 words before any occurrence of any of its status, enum or path literals in
the answer. If unsure, do not pre-check. A missing literal needs no negation test.

This is a blunt instrument, so it is calibrated (eval/calibration_claims.yaml) and compared with
the judge consensus before it is trusted; see the worklog.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# A number stands alone: not inside a word and not part of a longer dotted number, but a
# sentence-final full stop after it is fine.
_L = r"(?<!\w)(?<!\d\.)"
_R = r"(?!\w)(?!\.\d)"
STATUS_RE = re.compile(
    rf"{_L}(?:200|201|204|301|302|400|401|403|404|405|409|410|422|429|500|502|503){_R}"
)
ENUM_RE = re.compile(r"\b(?:PUBLIC|PROTECTED|PRIVATE)\b")
RELEASE_RE = re.compile(rf"{_L}(?:0\.3[01]|R[12]){_R}")
_SEG = r"(?:[A-Za-z0-9_.\-]+|<[^>\s]+>|\{[^}\s]+\}|:[A-Za-z_]+)"
PATH_RE = re.compile(rf"(?<![\w/<])/{_SEG}(?:/{_SEG})*(?<![.,;:\-])")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
UPPER_NAME_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
CAMEL_RE = re.compile(r"\b(?:[a-z]+[A-Z][A-Za-z0-9]*|[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*)\b")
NEG_RE = re.compile(
    r"\b(?:not|no|never|cannot|without|nor|neither|except|unlike|instead of|rather than)\b|n't\b",
    re.IGNORECASE,
)
NEG_WINDOW = 3
# camelCase words that are product or tool names, not setting or field names
_NOT_NAMES = frozenset(["github", "playwright", "javascript", "typescript", "openapi", "oauth"])


@dataclass(frozen=True)
class Literal:
    kind: str  # status | enum | release | path | name
    text: str


def _is_name_noise(s: str) -> bool:
    return s.lower() in _NOT_NAMES


def extract_literals(claim: str) -> list[Literal]:
    """Literals of one claim, in order of first appearance, without repeats."""
    found: list[tuple[int, Literal]] = []
    taken: list[tuple[int, int]] = []

    def add(m: re.Match[str], kind: str, text: str | None = None) -> None:
        if any(a <= m.start() < b for a, b in taken):
            return
        taken.append((m.start(), m.end()))
        found.append((m.start(), Literal(kind, text or m.group(0))))

    for m in BACKTICK_RE.finditer(claim):
        inner = m.group(1).strip()
        if inner.startswith("/"):
            add(m, "path", inner)
        elif STATUS_RE.fullmatch(inner):
            add(m, "status", inner)
        elif inner:
            add(m, "name", inner)
    for m in PATH_RE.finditer(claim):
        if m.group(0).count("/") >= 2 or m.group(0).startswith("/api"):
            add(m, "path")
    for m in ENUM_RE.finditer(claim):
        add(m, "enum")
    for m in RELEASE_RE.finditer(claim):
        add(m, "release")
    for m in STATUS_RE.finditer(claim):
        add(m, "status")
    for m in UPPER_NAME_RE.finditer(claim):
        add(m, "name")
    for m in CAMEL_RE.finditer(claim):
        if not _is_name_noise(m.group(0)):
            add(m, "name")
    out: list[Literal] = []
    for _, lit in sorted(found, key=lambda x: x[0]):
        if lit not in out:
            out.append(lit)
    return out


def _norm_name(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _path_regex(path: str) -> re.Pattern[str]:
    segs = [s for s in path.strip("/").split("/") if s]
    parts = []
    for s in segs:
        if s[0] in "<{:":
            parts.append(r"[^/\s]+")
        else:
            parts.append(re.escape(s))
    return re.compile(r"(?<![\w/])/" + "/".join(parts) + r"(?![\w\-])", re.IGNORECASE)


def _spans(lit: Literal, text: str) -> list[tuple[int, int]]:
    """Character spans where the literal occurs in text (normalised match)."""
    if lit.kind == "status":
        return [m.span() for m in re.finditer(rf"{_L}{re.escape(lit.text)}{_R}", text)]
    if lit.kind == "enum":
        return [m.span() for m in re.finditer(rf"\b{lit.text}\b", text, re.IGNORECASE)]
    if lit.kind == "release":
        return [m.span() for m in re.finditer(rf"{_L}{re.escape(lit.text)}{_R}", text)]
    if lit.kind == "path":
        return [m.span() for m in _path_regex(lit.text).finditer(text)]
    want = _norm_name(lit.text)
    if not want:
        return []
    return [m.span() for m in re.finditer(r"[A-Za-z0-9_.\-]+", text) if _norm_name(m.group(0)) == want]


def _negated_before(text: str, start: int) -> bool:
    """A negation cue within NEG_WINDOW words before position start."""
    head = text[:start]
    tail = " ".join(head.split()[-NEG_WINDOW:])
    return bool(NEG_RE.search(tail))


def precheck(claim: str, answer: str) -> str | None:
    """'yes', 'no' or None (not pre-checkable or unsure: send to the judges)."""
    lits = extract_literals(claim)
    if not any(lit.kind != "release" for lit in lits):
        return None
    for lit in lits:
        if lit.kind != "release" and any(_negated_before(claim, a) for a, _ in _spans(lit, claim)):
            return None
    spans = {lit: _spans(lit, answer) for lit in lits}
    if any(not s for s in spans.values()):
        return "no"
    for lit, ss in spans.items():
        if lit.kind in ("status", "enum", "path") and any(_negated_before(answer, a) for a, _ in ss):
            return None
    return "yes"


def is_prechecked(claim: str) -> bool:
    """True when the claim carries at least one non-release literal (answer-independent test)."""
    return any(lit.kind != "release" for lit in extract_literals(claim))
