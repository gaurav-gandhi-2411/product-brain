from __future__ import annotations

import json
import random
import sqlite3
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from brain import asof, canon, conflicts, db, extract, livefacts, reconcile, update
from brain.ontology import source_type
from brain.redact import mask

DERIVED = ("fact", "fact_evidence", "fact_merge", "conflict", "canon_group", "update_log")


def clear_derived(con: sqlite3.Connection) -> dict[str, int]:
    """Empty every table the fact stages write. Only ever called on a throwaway copy."""
    out = {}
    for t in DERIVED:
        out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        con.execute(f"DELETE FROM {t}")
    con.execute("DROP TABLE IF EXISTS fact_fts")
    con.commit()
    return out


def full_rebuild(
    con: sqlite3.Connection, release: str, runner: extract.Runner | None = None,
    canon_runner: canon.Runner | None = None,
) -> dict[str, Any]:  # fmt: skip
    """The R1 pipeline, parametrised by release: extract every selected source, canon, conflicts."""
    stats: dict[str, Any] = {"release": release, "phases": {}}
    t0 = time.time()
    with update.phase(stats, "extract") as rec:
        rec.update(extract.run_ingest(con, release, runner))
    with update.phase(stats, "ui_facts") as rec:
        rec.update(livefacts.run_live(con, release))
    with update.phase(stats, "canon") as rec:
        c = canon.run(con, release, canon_runner)
        rec.update({k: c[k] for k in ("groups_sent", "batches", "classes_merged",
                                      "facts_absorbed", "guard_rejections")})  # fmt: skip
    with update.phase(stats, "conflicts") as rec:
        rec.update(conflicts.run(con, release, bridge=True))
        rec.pop("import", None)
    stats["wall_s_total"] = round(time.time() - t0, 2)
    keys = ("calls", "cache_hits", "tokens_in", "tokens_out", "cost_usd")
    stats["llm_total"] = {k: sum(p["llm"][k] for p in stats["phases"].values()) for k in keys}
    stats["llm_total"]["cost_usd"] = round(stats["llm_total"]["cost_usd"], 4)
    stats["counts"] = {"facts_valid": len(asof.valid_facts(con, release)),
                       "types": asof.type_counts(con, release)}  # fmt: skip
    return stats


# ---------- agreement ----------


def _aliases(con: sqlite3.Connection) -> dict[int, set[tuple[str, str, str]]]:
    """Per surviving fact, the triples canon folded into it, so a paraphrase still counts."""
    out: dict[int, set[tuple[str, str, str]]] = defaultdict(set)
    merged = {int(o): int(n) for o, n in con.execute("SELECT old_id, new_id FROM fact_merge")}
    for new, note in con.execute("SELECT new_id, class_note FROM fact_merge"):
        d = json.loads(note)
        if d.get("subj") and d.get("pred"):
            fin = reconcile.final_id(con, merged, int(new))
            out[fin] |= {(d["subj"], d["pred"], m["obj"]) for m in d["members"]}
    return out


def _facts(con: sqlite3.Connection, release: str) -> dict[tuple[str, str, str], int]:
    return {(s, p, o): i for i, s, p, o in asof.valid_facts(con, release)}


def _cause(
    con: sqlite3.Connection, fid: int, triple: tuple[str, str, str],
    other: dict[tuple[str, str, str], int], other_con: sqlite3.Connection, release: str,
    side: str,
) -> str:  # fmt: skip
    """One line, rule based. Not a model's reading and not checked by hand."""
    same = [o for (s, p, o) in other if (s, p) == triple[:2]]
    ev = [s for (s,) in con.execute("SELECT source_id FROM fact_evidence WHERE fact_id = ?",
                                    (fid,))]  # fmt: skip
    klass = {i: c for i, c in con.execute(
        "SELECT id, json_extract(attrs, '$.delta') FROM node WHERE type = 'Source'")}  # fmt: skip
    ok = asof.alive(con, release)
    here = [e for e in ev if e in ok]
    kinds = {klass.get(e) or "carried" for e in here}
    types = sorted({source_type(e) for e in here})
    if side == "incremental" and kinds == {"carried"}:
        why = "its only evidence is an R1 issue or PR outside the R2 window, the full build reads R2 only"
    elif side == "incremental" and kinds <= {"unchanged", "carried"}:
        why = "extracted at R1 from a source that did not change, the full R2 pass did not state it"
    elif side == "full" and kinds <= {"unchanged"}:
        why = "the full pass found it in an unchanged source that the R1 pass phrased differently or missed"
    elif side == "full" and "added" in kinds:
        why = "from a source new at R2, and the incremental run phrased or batched it differently"
    else:
        why = (
            "from a source that changed at R2, batches differed so the model stated it differently"
        )
    if same:
        why += f"; other side has {triple[0]} / {triple[1]} as '{mask(same[0])[:60]}'"
    return f"{why} (types {','.join(types)})"


def agreement(
    inc: sqlite3.Connection, full: sqlite3.Connection, release: str, n_samples: int = 10
) -> dict[str, Any]:  # fmt: skip
    a, b = _facts(inc, release), _facts(full, release)
    a_al, b_al = _aliases(inc), _aliases(full)
    strict = a.keys() & b.keys()
    # a fact is found when it, or a phrasing canon folded into it, is a fact or a folded phrasing
    # on the other side
    a_all = set(a).union(*a_al.values())
    b_all = set(b).union(*b_al.values())
    a_hit = {t for t in a if ({t} | a_al.get(a[t], set())) & b_all}
    b_hit = {t for t in b if ({t} | b_al.get(b[t], set())) & a_all}
    ga, gb = {t[:2] for t in a}, {t[:2] for t in b}
    only_a = sorted(set(a) - a_hit, key=lambda t: a[t])
    only_b = sorted(set(b) - b_hit, key=lambda t: b[t])
    rng = random.Random(42)
    pick_a = rng.sample(only_a, min(n_samples // 2, len(only_a)))
    pick_b = rng.sample(only_b, min(n_samples - len(pick_a), len(only_b)))
    samples = []
    for t in pick_a:
        samples.append({"side": "incremental only", "id": a[t], "triple": [t[0], t[1], mask(t[2])],
                        "cause": _cause(inc, a[t], t, b, full, release, "incremental")})  # fmt: skip
    for t in pick_b:
        samples.append({"side": "full only", "id": b[t], "triple": [t[0], t[1], mask(t[2])],
                        "cause": _cause(full, b[t], t, a, inc, release, "full")})  # fmt: skip
    return {
        "incremental_facts": len(a), "full_facts": len(b),
        "strict_common": len(strict),
        "strict_precision_of_incremental": round(len(strict) / max(len(a), 1), 3),
        "strict_recall_of_full": round(len(strict) / max(len(b), 1), 3),
        "lenient_incremental_found_in_full": len(a_hit),
        "lenient_full_found_in_incremental": len(b_hit),
        "lenient_precision_of_incremental": round(len(a_hit) / max(len(a), 1), 3),
        "lenient_recall_of_full": round(len(b_hit) / max(len(b), 1), 3),
        "groups_incremental": len(ga), "groups_full": len(gb), "groups_common": len(ga & gb),
        "group_precision": round(len(ga & gb) / max(len(ga), 1), 3),
        "group_recall": round(len(ga & gb) / max(len(gb), 1), 3),
        "incremental_only": len(only_a), "full_only": len(only_b), "samples": samples,
    }  # fmt: skip


def evidence_types(con: sqlite3.Connection, release: str) -> dict[str, int]:
    """Valid facts by how many distinct source types stand behind them at the release."""
    t = asof.types_at(con, release)
    dist: dict[str, int] = defaultdict(int)
    for ts in t.values():
        dist[str(len(ts))] += 1
    return dict(dist)


def open_copy(path: str | Path) -> sqlite3.Connection:
    p = Path(path).resolve()
    if p == db.DEFAULT_DB.resolve():
        raise SystemExit("refusing to touch the real brain.db: pass a throwaway copy")
    return db.connect(p)
