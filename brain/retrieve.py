from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from brain import db
from brain.live.investigator import Investigator, NotAvailable
from brain.ontology import TYPE_BASE, source_type
from brain.redact import mask

MAX_TEXT = 400
ROUTES = ("graph", "text", "image", "code_rg", "live")
TEXT_KINDS = ("doc", "test", "issue", "pr", "ui", "live_observation", "code")
# crawl rows (ui) lead; live_observation rows only exist once a query-time run has stored some
KIND_GROUPS = (("ui", "live_observation"), ("doc",), ("test",), ("code",), ("issue", "pr"))
PER_GROUP = 3
# facts a query-time run or a person wrote; --no-memory hides them, and procedures too
MEMORY_CREATORS = ("live", "correction")
PROBE_BASE = 0.95  # a probe is a live look at the running app
CODE_GLOBS = ("*.go", "*.ts", "*.tsx", "*.proto", "*.sql", "*.yaml", "*.yml")
_STOP_WORDS = (
    "a an and are as at be but by can do does for from how i if in is it its me my of on or "
    "so that the their then there they this to was we what when where which who why will with "
    "you your not no should would could any"
)
_STOP = frozenset(_STOP_WORDS.split())
# live route calls per question, each runs one investigation per release. The second one only
# runs on a goal the agent builds from the planner's `missing` list (agent.live_from_missing)
LIVE_PER_QUESTION = 2
HINT_KINDS = ("code", "doc", "test")
_ENDPOINT = re.compile(
    r"(?:\b(?:GET|POST|PUT|PATCH|DELETE)\s+)?/api/v\d/[A-Za-z0-9_./{}:<>%?=&*-]+"
)


def endpoint_hints(hits: list[Hit], cap: int = 10) -> list[str]:
    """Api paths named in already retrieved code, doc and test rows, for the live investigator."""
    out: list[str] = []
    for h in hits:
        if h.kind not in HINT_KINDS:
            continue
        for m in _ENDPOINT.finditer(h.text):
            s = m.group(0).strip(".,;:)")
            if s not in out:
                out.append(s)
    return out[:cap]


@dataclass
class Hit:
    source_id: str
    release: str
    kind: str
    confidence: float
    text: str
    meta: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id, "release": self.release, "kind": self.kind,
            "confidence": self.confidence, "text": self.text, "meta": self.meta,
        }  # fmt: skip


@dataclass
class RouteResult:
    route: str
    hits: list[Hit]
    error: str | None = None


@lru_cache(maxsize=1)
def release_order() -> list[str]:
    return list(db.load_yaml("releases.yaml"))


def release_ok(valid_from: str | None, valid_to: str | None, rel: str) -> bool:
    """True when a fact holds at release `rel`: valid_from <= rel <= valid_to (D8: valid_to is
    the last release it holds, so a fact retired at R1 still answers R1 questions)."""
    order = release_order()
    i = order.index(rel)
    if valid_from and order.index(valid_from) > i:
        return False
    return not (valid_to and order.index(valid_to) < i)


def base_conf(source_id: str) -> float:
    if source_id.startswith("probe:"):
        return PROBE_BASE
    return TYPE_BASE[source_type(source_id)]


def _clip(text: str, n: int = MAX_TEXT) -> str:
    t = mask(text).strip()
    return t if len(t) <= n else t[: n - 3].rstrip() + "..."


def terms(query: str, limit: int = 20) -> list[str]:
    """Search words: lower-cased, stop words out, underscores split, plain plural added."""
    out: list[str] = []
    for w in re.findall(r"[A-Za-z0-9_]+", query):
        w = w.lower()
        parts = [w, *w.split("_")] if "_" in w else [w]
        for p in parts:
            if len(p) < 2 or p in _STOP or p in out:
                continue
            out.append(p)
            # text_fts has no stemmer, so search both number forms
            alt = p[:-1] if p.endswith("s") and len(p) > 3 else p + "s"
            if alt not in out:
                out.append(alt)
    return out[:limit]


def fts_query(query: str) -> str:
    return " OR ".join(f'"{t}"' for t in terms(query))


def ensure_fact_fts(path: str | Path | None = None) -> None:
    """Build or refresh the search table over fact text. Call once from one thread before readers."""
    con = db.connect(path)
    con.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS fact_fts USING fts5("
        "fact_id UNINDEXED, text, tokenize='porter unicode61')"
    )
    n = con.execute("SELECT count(*) FROM fact").fetchone()[0]
    have = con.execute("SELECT count(*), coalesce(max(fact_id), 0) FROM fact_fts").fetchone()
    top = con.execute("SELECT coalesce(max(id), 0) FROM fact").fetchone()[0]
    if (have[0], have[1]) != (n, top):
        con.execute("DELETE FROM fact_fts")
        rows = con.execute("SELECT id, subj, pred, obj FROM fact").fetchall()
        for fid, s, p, o in rows:
            spans = con.execute(
                "SELECT span FROM fact_evidence WHERE fact_id = ?", (fid,)
            ).fetchall()
            blob = " ".join((x[0] or "")[:200] for x in spans[:3])
            con.execute(
                "INSERT INTO fact_fts(fact_id, text) VALUES (?, ?)",
                (fid, f"{s} {p.replace('_', ' ')} {o} {blob}"),
            )
        con.commit()
    # The labels in ui ids (expiring_share_after, gone_file_with_share_after) name the scenario
    # and appear nowhere in the observation text, so they get their own small index.
    con.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS source_fts USING fts5("
        "source_id UNINDEXED, name, tokenize='porter unicode61')"
    )
    ids = [r[0] for r in con.execute("SELECT source_id FROM text_fts WHERE kind = 'ui'")]
    have_ids = {r[0] for r in con.execute("SELECT source_id FROM source_fts")}
    if have_ids != set(ids):
        con.execute("DELETE FROM source_fts")
        con.executemany(
            "INSERT INTO source_fts(source_id, name) VALUES (?, ?)",
            [(i, re.sub(r"[:_]", " ", i)) for i in ids],
        )
        con.commit()
    con.close()


class Retriever:
    """One per worker thread: it owns a read-only connection."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        memory: bool = True,
        investigator: Investigator | None = None,
        code_root: Path | None = None,
    ) -> None:
        p = Path(db_path or db.DEFAULT_DB)
        self.con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        self.memory = memory
        self.investigator: Investigator = investigator or NotAvailable()
        self.live_calls = 0  # the agent resets this per question
        self.live_hints: list[str] = []
        self.investigations: list[Any] = []  # what the live investigator ran, for `ask --learn`
        self.code_root = code_root or (db.ROOT / "data" / "raw")
        self._chunks: dict[tuple[str, str], list[tuple[int, str]]] = {}

    def close(self) -> None:
        self.con.close()

    # ---- graph ---------------------------------------------------------------------------
    def _evidence(self, fid: int) -> list[tuple[str, str]]:
        rows = self.con.execute(
            "SELECT source_id, span FROM fact_evidence WHERE fact_id = ?", (fid,)
        ).fetchall()
        return [(a, mask(b or "")) for a, b in rows]

    def _conflict_for(self, fid: int, rel: str) -> dict[str, Any] | None:
        r = self.con.execute(
            "SELECT fact_a, fact_b, rule_applied, winner, note FROM conflict "
            "WHERE (fact_a = ? OR fact_b = ?) AND (release IS NULL OR release = ?) LIMIT 1",
            (fid, fid, rel),
        ).fetchone()  # fmt: skip
        if not r:
            return None
        a, b, rule, winner, note = r
        other = b if a == fid else a
        # the conflict stage leaves winner empty exactly when both sides have the same rank
        return {
            "fact_a": a, "fact_b": b, "other_fact": other, "rule": rule, "winner": winner,
            "note": _clip(note or "", 600), "equal_rank": winner is None,
        }  # fmt: skip

    def _fact_hit(self, row: tuple[Any, ...], rel: str, hop: int, rank: float) -> Hit:
        fid, subj, pred, obj, conf, vf, vt, status, by = row
        ev = self._evidence(fid)
        meta: dict[str, Any] = {
            "fact_id": fid, "status": status, "created_by": by, "valid_from": vf,
            "valid_to": vt, "hop": hop, "rank": rank,
            "evidence": [{"source_id": a, "span": s[:160]} for a, s in ev[:4]],
        }  # fmt: skip
        c = self._conflict_for(fid, rel)
        if c:
            meta["conflict"] = c
        text = _clip(f"{subj} | {pred} | {obj}")
        sid = ev[0][0] if ev else f"fact:{fid}"
        return Hit(sid, rel, "fact", float(conf or 0.0), text, meta)

    def _fact_rows(self, ids: list[int]) -> list[tuple[Any, ...]]:
        if not ids:
            return []
        q = ",".join("?" * len(ids))
        return self.con.execute(
            "SELECT id, subj, pred, obj, confidence, valid_from, valid_to, status, created_by "
            f"FROM fact WHERE id IN ({q})", ids,
        ).fetchall()  # fmt: skip

    def _fact_allowed(self, row: tuple[Any, ...], rel: str) -> bool:
        _, _, _, _, _, vf, vt, _, by = row
        if not self.memory and by in MEMORY_CREATORS:
            return False
        return release_ok(vf, vt, rel)

    def graph(self, query: str, releases: list[str], limit: int = 12) -> list[Hit]:
        out: list[Hit] = []
        fq = fts_query(query)
        if not fq:
            return out
        for rel in releases:
            ranked = self.con.execute(
                "SELECT fact_id, bm25(fact_fts) FROM fact_fts WHERE fact_fts MATCH ? "
                "ORDER BY bm25(fact_fts) LIMIT 80", (fq,),
            ).fetchall()  # fmt: skip
            score = {fid: -b for fid, b in ranked}
            rows = [r for r in self._fact_rows(list(score)) if self._fact_allowed(r, rel)]
            rows.sort(key=lambda r: (-score[r[0]], r[0]))
            top = rows[:limit]
            seen = {r[0] for r in top}
            hits = [self._fact_hit(r, rel, 0, round(score[r[0]], 3)) for r in top]
            hits += self._neighbours(top[:5], rel, seen)
            out += hits
            out += self._probes(query, rel)
            out += self._procedures(query, rel)
        return out

    def _neighbours(self, seeds: list[tuple[Any, ...]], rel: str, seen: set[int]) -> list[Hit]:
        """One hop: other facts on the same subject, or whose subject is a seed's object."""
        out: list[Hit] = []
        for r in seeds:
            subj, obj = r[1], r[3]
            rows = self.con.execute(
                "SELECT id, subj, pred, obj, confidence, valid_from, valid_to, status, created_by "
                "FROM fact WHERE (subj = ? OR subj = ? OR obj = ?) AND id != ? "
                "ORDER BY confidence DESC, id LIMIT 6", (subj, obj, subj, r[0]),
            ).fetchall()  # fmt: skip
            for n in rows:
                if n[0] in seen or not self._fact_allowed(n, rel):
                    continue
                seen.add(n[0])
                out.append(self._fact_hit(n, rel, 1, 0.0))
                if len(out) >= 10:
                    return out
        return out

    def _probes(self, query: str, rel: str) -> list[Hit]:
        want = {t for t in terms(query) if t not in ("live", "pub", "priv")}
        out: list[tuple[int, Hit]] = []
        rows = self.con.execute(
            "SELECT id, question_sig, release, sources_checked, result FROM probe WHERE release = ?",
            (rel,),
        ).fetchall()
        for pid, sig, r, checked, result in rows:
            have = set(terms(sig or ""))
            overlap = len(want & have)
            if overlap < 2:
                continue
            try:
                n = len(json.loads(checked or "[]"))
            except json.JSONDecodeError:
                n = 0
            txt = _clip(f"probe: {sig}; result: {result}; looked in {n} live observations")
            meta = {"probe_id": pid, "result": result, "overlap": overlap, "rank": overlap}
            out.append((overlap, Hit(f"probe:{pid}", r, "probe", PROBE_BASE, txt, meta)))
        out.sort(key=lambda p: -p[0])
        return [h for _, h in out[:4]]

    def _procedures(self, query: str, rel: str) -> list[Hit]:
        # TODO: M5 fills Procedure nodes; until then this finds nothing on the real db.
        if not self.memory:
            return []
        want = set(terms(query))
        out: list[Hit] = []
        for nid, name, attrs in self.con.execute(
            "SELECT id, name, attrs FROM node WHERE type = 'Procedure'"
        ).fetchall():
            a = json.loads(attrs or "{}")
            if a.get("release") not in (None, rel):
                continue
            body = f"{name} {a.get('text', '')}"
            if len(want & set(terms(body))) >= 2:
                out.append(Hit(nid, rel, "procedure", float(a.get("confidence", 0.8)),
                               _clip(body), {"rank": 0.0}))  # fmt: skip
        return out[:3]

    # ---- text ----------------------------------------------------------------------------
    def text(
        self, query: str, releases: list[str], kinds: list[str] | None = None, limit: int = 8
    ) -> list[Hit]:
        fq = fts_query(query)
        use = [k for k in (kinds or TEXT_KINDS) if k in TEXT_KINDS] or list(TEXT_KINDS)
        if not fq:
            return []
        # one pool for everything lets the 250 issues and PRs crowd out the few live rows
        groups = [[k for k in g if k in use] for g in KIND_GROUPS]
        groups = [g for g in groups if g]
        per = limit if len(groups) == 1 else PER_GROUP
        out: list[Hit] = []
        for rel in releases:
            for g in groups:
                if g[0] == "ui":
                    out += self._by_label(fq, rel, per)
                kq = ",".join("?" * len(g))
                rows = self.con.execute(
                    "SELECT source_id, release, kind, path, title, "
                    "snippet(text_fts, 5, '', '', ' ... ', 60), substr(text, 1, 600), "
                    f"bm25(text_fts) FROM text_fts WHERE text_fts MATCH ? AND release = ? "
                    f"AND kind IN ({kq}) ORDER BY bm25(text_fts) LIMIT ?", (fq, rel, *g, per),
                ).fetchall()  # fmt: skip
                for sid, r, kind, path, title, snip, head, bm in rows:
                    body = head if kind in ("live_observation", "ui") else snip
                    out.append(Hit(sid, r, kind, base_conf(sid), _clip(f"{title}: {body}"),
                                   {"path": path, "rank": round(-bm, 3)}))  # fmt: skip
        return out

    def _by_label(self, fq: str, rel: str, per: int) -> list[Hit]:
        try:
            ids = self.con.execute(
                "SELECT source_id FROM source_fts WHERE source_fts MATCH ? AND source_id LIKE ? "
                "ORDER BY bm25(source_fts) LIMIT ?", (fq, f"ui:{rel}:%", per),
            ).fetchall()  # fmt: skip
        except sqlite3.OperationalError:
            return []  # index not built, the plain text search still runs
        out: list[Hit] = []
        for (sid,) in ids:
            r = self.con.execute(
                "SELECT title, substr(text, 1, 600), path FROM text_fts WHERE source_id = ?", (sid,)
            ).fetchone()
            if r:
                out.append(Hit(sid, rel, "ui", base_conf(sid),
                               _clip(f"{r[0]}: {r[1]}"), {"path": r[2], "rank": 0.0, "by": "label"}))  # fmt: skip
        return out

    # ---- image ---------------------------------------------------------------------------
    def image(
        self, query: str, releases: list[str], role: str | None = None, limit: int = 6
    ) -> list[Hit]:
        fq = fts_query(query)
        out: list[Hit] = []
        if not fq:
            return out
        for rel in releases:
            rows = self.con.execute(
                "SELECT source_id, title, substr(text, 1, 500), bm25(text_fts) FROM text_fts "
                "WHERE text_fts MATCH ? AND release = ? AND kind = 'ui' ORDER BY bm25(text_fts) "
                "LIMIT 30", (fq, rel),
            ).fetchall()  # fmt: skip
            n = 0
            for sid, title, dom, bm in rows:
                img = self.con.execute(
                    "SELECT id, route, role, caption, path FROM image WHERE source_id = ? "
                    "AND release = ?", (sid, rel),
                ).fetchone()  # fmt: skip
                if not img or (role and img[2] != role):
                    continue
                meta = {
                    "screenshot_id": img[0], "route": img[1], "role": img[2], "caption": img[3],
                    "path": img[4], "rank": round(-bm, 3),
                }  # fmt: skip
                out.append(
                    Hit(sid, rel, "ui", base_conf(sid), _clip(f"{img[3]}. DOM: {dom}"), meta)
                )
                n += 1
                if n >= limit:
                    break
        return out

    # ---- code ----------------------------------------------------------------------------
    def _chunk_index(self, rel: str, path: str) -> list[tuple[int, str]]:
        key = (rel, path)
        if key not in self._chunks:
            rows = self.con.execute(
                "SELECT id, json_extract(attrs, '$.line') FROM node WHERE id LIKE ? AND "
                "json_extract(attrs, '$.path') = ? AND json_extract(attrs, '$.kind') = 'code'",
                (f"code:{rel}:%", path),
            ).fetchall()
            self._chunks[key] = sorted((int(ln or 0), cid) for cid, ln in rows)
        return self._chunks[key]

    def _chunk_for(self, rel: str, path: str, line: int) -> str | None:
        best: str | None = None
        for start, cid in self._chunk_index(rel, path):
            if start <= line:
                best = cid
        return best

    def code_rg(self, query: str, releases: list[str], limit: int = 10) -> list[Hit]:
        words = [w for w in re.split(r"[\s|,]+", query) if len(w) >= 3 and w.lower() not in _STOP]
        if not words:
            return []
        out: list[Hit] = []
        for rel in releases:
            root = self.code_root / f"code_{rel}"
            if not root.is_dir():
                continue
            lines = _grep(words, root)
            lines.sort(key=lambda t: (-t[3], t[0], t[1]))
            per_file: dict[str, int] = {}
            n = 0
            for path, ln, text, score in lines:
                if per_file.get(path, 0) >= 3:
                    continue
                cid = self._chunk_for(rel, path, ln)
                if not cid:
                    continue
                per_file[path] = per_file.get(path, 0) + 1
                out.append(Hit(cid, rel, "code", base_conf(cid), _clip(f"{path}:{ln}: {text}"),
                               {"path": path, "line": ln, "rank": float(score)}))  # fmt: skip
                n += 1
                if n >= limit:
                    break
        return out

    # ---- live ----------------------------------------------------------------------------
    def live(self, goal: str, role: str, releases: list[str], mode: str = "read") -> RouteResult:
        hits: list[Hit] = []
        err: str | None = None
        if self.live_calls >= LIVE_PER_QUESTION:
            return RouteResult("live", [], "live budget used: two investigations per question")
        self.live_calls += 1
        for rel in releases:
            extra = {"hints": self.live_hints} if self.live_hints else {}
            res = self.investigator(goal, role or "guest", rel, mode, **extra)
            if res.get("investigation") is not None:
                self.investigations.append(res["investigation"])
            if res.get("error"):
                err = str(res["error"])
            for o in res.get("observations", []):
                sid = str(o.get("source_id", ""))
                hits.append(
                    Hit(
                        sid,
                        o.get("release", rel),
                        "live_observation",
                        float(o.get("confidence", 0.95)),
                        _clip(str(o.get("text", ""))),
                        {"mode": mode, "role": role},
                    )
                )
        return RouteResult("live", hits, err)

    # ---- dispatch ------------------------------------------------------------------------
    def run(self, spec: dict[str, Any], releases: list[str]) -> RouteResult:
        """One planner route spec -> normalised hits. Unknown routes are an error, not a crash."""
        route = str(spec.get("route", ""))
        q = str(spec.get("query", ""))
        try:
            if route == "graph":
                return RouteResult(route, self.graph(q, releases))
            if route == "text":
                return RouteResult(route, self.text(q, releases, spec.get("kinds")))
            if route == "image":
                return RouteResult(route, self.image(q, releases, spec.get("role")))
            if route == "code_rg":
                return RouteResult(route, self.code_rg(q, releases))
            if route == "live":
                return self.live(q, str(spec.get("role") or "guest"), releases,
                                 str(spec.get("mode") or "read"))  # fmt: skip
        except sqlite3.Error as e:
            return RouteResult(route, [], f"db error: {e}")
        return RouteResult(route, [], f"unknown route {route!r}")


def _grep(words: list[str], root: Path) -> list[tuple[str, int, str, int]]:
    """(relative path, line no, line, distinct words on the line). rg when present, else python."""
    low = [w.lower() for w in words]
    rg = shutil.which("rg")
    raw: list[tuple[str, int, str]] = []
    if rg:
        argv = [rg, "-n", "--no-heading", "-F", "-i", "--max-columns", "300", "-g", "!*_test.go"]
        for g in CODE_GLOBS:
            argv += ["-g", g]
        for w in words:
            argv += ["-e", w]
        # TODO: this branch is not exercised here (no rg on this machine); the python one is.
        p = subprocess.run(argv + ["."], cwd=root, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", check=False)  # fmt: skip
        for ln in p.stdout.splitlines():
            m = re.match(r"^(.+?):(\d+):(.*)$", ln)
            if m:
                raw.append((m.group(1).replace("\\", "/").removeprefix("./"), int(m.group(2)),
                            m.group(3)))  # fmt: skip
    else:
        for f in root.rglob("*"):
            if not f.is_file() or not any(f.match(g) for g in CODE_GLOBS):
                continue
            rel = f.relative_to(root).as_posix()
            try:
                body = f.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for i, line in enumerate(body, 1):
                ll = line.lower()
                if any(w in ll for w in low):
                    raw.append((rel, i, line))
    return [(p, n, t.strip()[:300], sum(w in t.lower() for w in low)) for p, n, t in raw]
