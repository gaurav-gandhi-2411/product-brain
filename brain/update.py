from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from brain import asof, canon, conflicts, delta, extract, livefacts, reconcile
from brain.db import ROOT
from brain.extract import llm_stats, log_offset
from brain.ontology import fact_key, source_type
from brain.redact import mask

OUT = ROOT / "out"
SAMPLES = 25


class UpdateIncompleteError(RuntimeError):
    """A model batch failed, so nothing past extraction ran and no fact was retired."""


@contextmanager
def phase(stats: dict[str, Any], name: str) -> Iterator[dict[str, Any]]:
    """Wall seconds and the model calls made inside the block."""
    off, t0, rec = log_offset(), time.time(), {}
    yield rec
    rec["wall_s"] = round(time.time() - t0, 2)
    rec["llm"] = llm_stats(off)
    stats["phases"][name] = rec


def bump(con: sqlite3.Connection, release: str, key: str, n: int) -> None:
    con.execute(
        "INSERT INTO update_log(release, key, n) VALUES (?,?,?) "
        "ON CONFLICT(release, key) DO UPDATE SET n = n + excluded.n", (release, key, n),
    )  # fmt: skip


def logged(con: sqlite3.Connection, release: str) -> dict[str, int]:
    return dict(con.execute("SELECT key, n FROM update_log WHERE release = ?", (release,)))


def touched_chunks(
    con: sqlite3.Connection, release: str
) -> tuple[list[extract.Chunk], dict[str, Any]]:  # fmt: skip
    """The R1 selection rules over the release, then only sources that changed or are new."""
    chunks, cuts = extract.select_chunks(con, release)
    cls = {i: c for i, c in con.execute(
        "SELECT id, json_extract(attrs, '$.delta') FROM node WHERE type = 'Source' "
        "AND json_extract(attrs, '$.release') = ?", (release,))}  # fmt: skip
    keep = [c for c in chunks if cls.get(c.id) in ("changed", "added")]
    return keep, {"selected": len(chunks), "touched": len(keep),
                  "skipped_unchanged": len(chunks) - len(keep), "cuts": cuts}  # fmt: skip


def counts(con: sqlite3.Connection, frm: str, to: str) -> dict[str, Any]:
    """Everything derivable from rows, so a rerun reports the same numbers."""
    ok = asof.alive(con, to)
    ev: dict[int, list[str]] = {}
    for fid, sid in con.execute("SELECT fact_id, source_id FROM fact_evidence"):
        ev.setdefault(fid, []).append(sid)
    klass = {i: c for i, c in con.execute(
        "SELECT id, json_extract(attrs, '$.delta') FROM node WHERE type = 'Source' "
        "AND json_extract(attrs, '$.release') = ?", (to,))}  # fmt: skip
    old = {
        r[0]: r[1]
        for r in con.execute(
            "SELECT id, valid_from FROM fact WHERE valid_to IS NULL AND valid_from != ?", (to,)
        )
    }
    via = {"re_extracted": 0, "unchanged_twin_only": 0, "carried_issue_only": 0}
    for fid in old:
        cls = {klass.get(s) for s in ev.get(fid, []) if s in ok}
        if cls & {"changed", "added"}:
            via["re_extracted"] += 1
        elif "unchanged" in cls:
            via["unchanged_twin_only"] += 1
        else:
            via["carried_issue_only"] += 1
    new = con.execute("SELECT COUNT(*) FROM fact WHERE valid_from = ?", (to,)).fetchone()[0]
    retired = con.execute("SELECT COUNT(*) FROM fact WHERE status = 'retired' AND valid_to = ?",
                          (frm,)).fetchone()[0]  # fmt: skip
    log = logged(con, to)
    return {
        "facts_valid_at_from": len(asof.valid_facts(con, frm)),
        "facts_valid_at_to": len(asof.valid_facts(con, to)),
        "carried_from_r1": len(old), "carried_via": via, "new": new, "retired": retired,
        "retirement_candidates": log.get("candidates", 0),
        "rescued_by_canon": log.get("rescued", 0),
        "types_at_from": asof.type_counts(con, frm), "types_at_to": asof.type_counts(con, to),
    }  # fmt: skip


def why_retired(con: sqlite3.Connection, fid: int, frm: str, to: str) -> list[dict[str, str]]:
    """Each source behind a retired fact and what happened to it between the releases."""
    out = []
    for sid, span in con.execute("SELECT source_id, span FROM fact_evidence WHERE fact_id = ?",
                                 (fid,)):  # fmt: skip
        a = con.execute("SELECT source_key, content_hash FROM source_version "
                        "WHERE node_id = ? AND release = ?", (sid, frm)).fetchone()  # fmt: skip
        if not a:
            continue
        b = con.execute("SELECT node_id, content_hash FROM source_version "
                        "WHERE source_key = ? AND release = ?", (a[0], to)).fetchone()  # fmt: skip
        state = "removed" if not b else "unchanged" if b[1] == a[1] else "changed"
        out.append({"source_id": sid, "state": state, "r2_node": b[0] if b else "",
                    "span": mask(span or "")[:160]})  # fmt: skip
    return out


def replacement(con: sqlite3.Connection, fid: int, to: str) -> list[dict[str, Any]]:
    """Facts valid at the new release on the same subject and predicate (same key if keyed)."""
    s, p, o = con.execute("SELECT subj, pred, obj FROM fact WHERE id = ?", (fid,)).fetchone()
    key = fact_key(p, s, o)
    out = []
    for i, s2, p2, o2 in asof.valid_facts(con, to):
        if (s2, p2) == (s, p) and i != fid and (key is None or fact_key(p2, s2, o2) == key):
            out.append({"id": i, "obj": mask(o2)})
    return out[:3]


def evidence_rows(con: sqlite3.Connection, fid: int, rel: str) -> list[dict[str, str]]:
    ok = asof.alive(con, rel)
    return [{"source_id": s, "span": mask(sp or "")[:160]} for s, sp in con.execute(
        "SELECT source_id, span FROM fact_evidence WHERE fact_id = ?", (fid,)) if s in ok]  # fmt: skip


def changes(con: sqlite3.Connection, frm: str, to: str) -> dict[str, Any]:
    retired = []
    for fid, s, p, o, conf in con.execute(
        "SELECT id, subj, pred, obj, confidence FROM fact WHERE status = 'retired' "
        "AND valid_to = ? ORDER BY id", (frm,)
    ):  # fmt: skip
        retired.append({"id": fid, "triple": [s, p, mask(o)], "confidence": conf,
                        "why": why_retired(con, fid, frm, to),
                        "replaced_by": replacement(con, fid, to)})  # fmt: skip
    new = []
    for fid, s, p, o, conf in con.execute(
        "SELECT id, subj, pred, obj, confidence FROM fact WHERE valid_from = ? ORDER BY id", (to,)
    ):  # fmt: skip
        new.append({"id": fid, "triple": [s, p, mask(o)], "confidence": conf,
                    "types": sorted({source_type(e["source_id"]) for e in evidence_rows(con, fid, to)}),
                    "evidence": evidence_rows(con, fid, to)[:4]})  # fmt: skip
    return {"retired": retired, "new": new}


def run(
    con: sqlite3.Connection, frm: str = "R1", to: str = "R2",
    runner: extract.Runner | None = None, canon_runner: canon.Runner | None = None,
    out_dir: Path | None = OUT,
) -> dict[str, Any]:  # fmt: skip
    """delta check -> extract touched -> reconcile -> canon on touched groups -> retire -> conflicts.
    Idempotent: a rerun reads the same cache, finds every triple and every retirement done."""
    stats: dict[str, Any] = {"from": frm, "to": to, "phases": {}}
    t_all = time.time()
    stats["before"] = {"types_at_from": asof.type_counts(con, frm)}
    with phase(stats, "delta") as rec:
        old, new = delta.load(con, frm), delta.load(con, to)
        res = delta.classify(old, new)
        delta.mark_nodes(con, res, old, new)
        rec["classes"] = {k: {c: len(v) for c, v in res[k].items()} for k in res}
    with phase(stats, "extend_unchanged") as rec:
        rec.update(reconcile.extend_unchanged(con, to))
        con.commit()
    with phase(stats, "extract") as rec:
        chunks, info = touched_chunks(con, to)
        drafts, more = extract.draft_chunks(chunks, runner)
        rec.update({**info, **more})
        lost = {k: v for k, v in more["drops"].items() if k.startswith("batch_")}
        if lost:
            # a missing batch would read as "no longer stated" and retire facts that still hold
            raise UpdateIncompleteError(f"extraction incomplete {lost}; rerun resumes from cache")
    with phase(stats, "ui_facts") as rec:
        ui = livefacts.derive(con, to)
        rec["facts"] = len(ui)
    with phase(stats, "reconcile") as rec:
        out = reconcile.apply_drafts(con, drafts + ui, to)
        cands = reconcile.unsupported(con, to)
        con.commit()
        rec.update({"drafts": out["drafts"], "extended_now": len(out["extended"]),
                    "new_now": len(out["new"]), "retirement_candidates": len(cands)})  # fmt: skip
    with phase(stats, "canon") as rec:
        groups = {
            tuple(r)
            for r in (
                con.execute("SELECT subj, pred FROM fact WHERE id = ?", (i,)).fetchone()
                for i in out["new"]
            )
        }
        rec["groups"] = len(groups)
        if groups:
            c = canon.run(con, to, canon_runner, scope=(True, groups))
            rec.update({k: c[k] for k in ("groups_sent", "batches", "classes_merged",
                                          "facts_absorbed", "guard_rejections")})  # fmt: skip
    with phase(stats, "retire") as rec:
        r = reconcile.retire(con, to, cands)
        bump(con, to, "candidates", r["candidates"])
        bump(con, to, "rescued", r["rescued"])
        rec.update({"candidates": r["candidates"], "rescued_now": r["rescued"],
                    "retired_now": len(r["retired"])})  # fmt: skip
        rec["confidence_changed"] = asof.recompute_confidence(con, to)
        con.commit()
    with phase(stats, "conflicts") as rec:
        rec.update(conflicts.run(con, to, bridge=True))
        rec["doc_vs_app_items"] = conflicts.doc_vs_app(con, to)
    stats["counts"] = counts(con, frm, to)
    stats["wall_s_total"] = round(time.time() - t_all, 2)
    stats["llm_total"] = {k: sum(p["llm"][k] for p in stats["phases"].values())
                          for k in ("calls", "cache_hits", "tokens_in", "tokens_out", "cost_usd")}  # fmt: skip
    stats["llm_total"]["cost_usd"] = round(stats["llm_total"]["cost_usd"], 4)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"update_{to}_stats.json").write_text(
            mask(json.dumps(stats, indent=1)), encoding="utf-8"
        )
        (out_dir / f"update_{to}_changes.json").write_text(
            mask(json.dumps(changes(con, frm, to), indent=1)), encoding="utf-8"
        )
    return stats


def check_staleness(con: sqlite3.Connection) -> dict[str, list[Any]]:
    """The three staleness checks. Every list in the result must be empty."""
    from brain.retrieve import release_ok

    order = asof.order()
    rels = [r for r in order if con.execute(
        "SELECT 1 FROM fact WHERE valid_from = ? LIMIT 1", (r,)).fetchone()]  # fmt: skip
    latest = rels[-1]
    ok = asof.alive(con, latest)
    bad: dict[str, list[Any]] = {"current_without_support": [], "as_of_mismatch": [],
                                 "retired_malformed": []}  # fmt: skip
    ev: dict[int, set[str]] = {}
    for fid, sid in con.execute("SELECT fact_id, source_id FROM fact_evidence"):
        ev.setdefault(fid, set()).add(sid)
    rows = con.execute("SELECT id, valid_from, valid_to, status FROM fact").fetchall()
    for fid, vf, vt, st in rows:
        if vt is None and st != "retired" and not (ev.get(fid, set()) & ok):
            bad["current_without_support"].append(fid)
    for r in rels:
        want = {fid for fid, vf, vt, _ in rows if release_ok(vf, vt, r)}
        got = {f[0] for f in asof.valid_facts(con, r)}
        if want != got:
            bad["as_of_mismatch"].append({"release": r, "extra": sorted(got - want),
                                          "missing": sorted(want - got)})  # fmt: skip
    first = order[0]
    r1 = asof.alive(con, first)
    for fid, vf, vt, st in rows:
        if st == "retired" and (vt != first or not (ev.get(fid, set()) & r1)):
            bad["retired_malformed"].append(fid)
    return bad
