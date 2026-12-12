from __future__ import annotations

import re
import statistics
from pathlib import Path
from typing import Any

from brain import db
from brain.locators import locator_recall, split_gold
from brain.retrieve import release_ok

# resolvable is the share of gold locators an id can stand for; abstain_ok and absent_probe are
# None on questions they do not apply to, so their means are over the relevant questions only
METRICS = ("ids_exist", "release_ok", "behaviour_exact", "behaviour_loose", "abstain_ok",
           "recall_cited", "recall_retrieved", "resolvable", "stale_free",
           "absent_probe")  # fmt: skip


def _loose(b: str) -> str:
    return "answer" if b in ("answer", "answer_with_conflict") else b


def _checkable(i: str) -> bool:
    """Query-time observations (live:) exist only in the run's own pool, nothing to look up."""
    return not i.startswith("live:")


def _absent_probe(con: Any, ids: list[str]) -> float:
    """1.0 when a cited probe row says not_found, the proof that a feature is absent."""
    for i in ids:
        if i.startswith("probe:"):
            r = con.execute("SELECT result FROM probe WHERE id = ?", (i.split(":", 1)[1],))
            row = r.fetchone()
            if row and row[0] == "not_found":
                return 1.0
    return 0.0


def _id_release(con: Any, i: str) -> str | None:
    if i.startswith("probe:"):
        r = con.execute("SELECT release FROM probe WHERE id = ?", (i.split(":", 1)[1],)).fetchone()
    else:
        r = con.execute(
            "SELECT json_extract(attrs, '$.release') FROM node WHERE id = ? AND type = 'Source'",
            (i,),
        ).fetchone()
    return r[0] if r else None


def score_one(row: dict[str, Any], q: dict[str, Any], con: Any) -> dict[str, Any]:
    scope = [s.strip() for s in re.split(r"->", q["release_scope"])]
    out: dict[str, Any] = {"qid": q["id"], "kind": q["kind"], "repeat": row.get("repeat", 0)}
    exp = q["expected_behavior"]
    gold = q["gold_evidence"]
    locs, n_app = split_gold(gold)
    out["resolvable"] = len(locs) / len(gold) if gold else None
    out["app_locators"] = n_app  # judged from the answer content in the later grading pass
    abstain = exp in ("unknown", "ask_human")
    absent = bool(q.get("provable_absent"))
    if row.get("status") == "error":
        # an error counts as a miss on every check except staleness, where nothing was served
        zeros = dict.fromkeys(
            ("ids_exist", "release_ok", "behaviour_exact", "behaviour_loose"), 0.0
        )
        return {**out, **zeros, "abstain_ok": 0.0 if abstain else None,
                "recall_cited": 0.0 if locs else None, "recall_retrieved": 0.0 if locs else None,
                "stale_free": 1.0, "absent_probe": 0.0 if absent else None,
                "error": row.get("error", "")}  # fmt: skip
    ids = row.get("evidence_ids", [])
    rels = [_id_release(con, i) for i in ids if _checkable(i)]
    out["ids_exist"] = float(all(r is not None for r in rels))
    out["release_ok"] = float(all(r in scope for r in rels if r is not None))
    out["behaviour_exact"] = float(row.get("behaviour") == exp)
    out["behaviour_loose"] = float(_loose(row.get("behaviour", "")) == _loose(exp))
    out["abstain_ok"] = float(row.get("behaviour") == exp) if abstain else None
    out["recall_cited"] = locator_recall(gold, ids)
    out["recall_retrieved"] = locator_recall(gold, row.get("retrieved_ids", []))
    out["absent_probe"] = _absent_probe(con, ids) if absent else None
    bad = [
        f for f in row.get("served_facts", [])
        if f["release"] not in scope or not release_ok(f["valid_from"], f["valid_to"], f["release"])
    ]  # fmt: skip
    out["stale_free"] = float(not bad)
    out["stale_facts"] = [f["fact_id"] for f in bad]
    out["behaviour"] = row.get("behaviour")
    out["expected"] = exp
    out["calls"] = row.get("calls", 0)
    out["wall_s"] = row.get("wall_s", 0.0)
    return out


def _mean(xs: list[float | None]) -> float | None:
    v = [x for x in xs if x is not None]
    return round(statistics.fmean(v), 3) if v else None


def _agg(rows: list[dict[str, Any]]) -> dict[str, Any]:
    d: dict[str, Any] = {"n": len(rows), "errors": sum("error" in r for r in rows)}
    for m in METRICS:
        d[m] = _mean([r.get(m) for r in rows])
    d["app_locators"] = sum(r.get("app_locators", 0) for r in rows)
    d["calls"] = _mean([r.get("calls") for r in rows if "error" not in r])
    d["wall_s"] = _mean([r.get("wall_s") for r in rows if "error" not in r])
    return d


def score_answers(
    rows: list[dict[str, Any]], questions: list[dict[str, Any]], db_path: str | Path | None = None
) -> dict[str, Any]:
    by_id = {q["id"]: q for q in questions}
    con = db.connect(db_path)
    per = [score_one(r, by_id[r["qid"]], con) for r in rows if r["qid"] in by_id]
    con.close()
    kinds = sorted({p["kind"] for p in per})
    return {
        "overall": _agg(per),
        "by_kind": {k: _agg([p for p in per if p["kind"] == k]) for k in kinds},
        "per_question": per,
    }


def table(scores: dict[str, Any]) -> str:
    cols = ["n", "errors", *METRICS, "app_locators", "calls", "wall_s"]
    short = {"behaviour_exact": "beh", "behaviour_loose": "beh~", "recall_cited": "rec_cit",
             "recall_retrieved": "rec_ret", "stale_free": "fresh", "release_ok": "rel_ok",
             "ids_exist": "ids", "abstain_ok": "abst", "absent_probe": "absent",
             "resolvable": "resolv", "app_locators": "app_loc"}  # fmt: skip
    head = f"{'kind':12} " + " ".join(f"{short.get(c, c):>8}" for c in cols)
    lines = [head]
    for name, d in [*scores["by_kind"].items(), ("ALL", scores["overall"])]:
        cells = [f"{'-' if d[c] is None else d[c]:>8}" for c in cols]
        lines.append(f"{name:12} " + " ".join(cells))
    return "\n".join(lines)
