from __future__ import annotations

import re
import statistics
from pathlib import Path
from typing import Any

from brain import db
from brain.retrieve import release_ok

METRICS = ("ids_exist", "release_ok", "behaviour_exact", "behaviour_loose", "recall_cited",
           "recall_retrieved", "stale_free")  # fmt: skip
_SHA = re.compile(r"@[0-9a-f]{7,40}")


def norm_id(i: str) -> str:
    """Drop the @sha of a code id so a gold id matches whichever blob the brain stored."""
    return _SHA.sub("", i)


def gold_recall(gold: list[str], got: list[str]) -> float | None:
    """Share of gold ids matched by prefix (after dropping @sha) by something in `got`."""
    if not gold:
        return None
    have = [norm_id(g) for g in got]
    hit = sum(any(h.startswith(norm_id(g)) for h in have) for g in gold)
    return hit / len(gold)


def _loose(b: str) -> str:
    return "answer" if b in ("answer", "answer_with_conflict") else b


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
    if row.get("status") == "error":
        # an error counts as a miss on every check except staleness, where nothing was served
        zeros = dict.fromkeys(
            ("ids_exist", "release_ok", "behaviour_exact", "behaviour_loose"), 0.0
        )
        return {**out, **zeros, "recall_cited": 0.0 if q["gold_evidence"] else None,
                "recall_retrieved": 0.0 if q["gold_evidence"] else None, "stale_free": 1.0,
                "error": row.get("error", "")}  # fmt: skip
    ids = row.get("evidence_ids", [])
    rels = [_id_release(con, i) for i in ids]
    out["ids_exist"] = float(all(r is not None for r in rels))
    out["release_ok"] = float(all(r in scope for r in rels if r is not None))
    exp = q["expected_behavior"]
    out["behaviour_exact"] = float(row.get("behaviour") == exp)
    out["behaviour_loose"] = float(_loose(row.get("behaviour", "")) == _loose(exp))
    out["recall_cited"] = gold_recall(q["gold_evidence"], ids)
    out["recall_retrieved"] = gold_recall(q["gold_evidence"], row.get("retrieved_ids", []))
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
    cols = ["n", "errors", *METRICS, "calls", "wall_s"]
    short = {"behaviour_exact": "beh", "behaviour_loose": "beh~", "recall_cited": "rec_cit",
             "recall_retrieved": "rec_ret", "stale_free": "fresh", "release_ok": "rel_ok",
             "ids_exist": "ids"}  # fmt: skip
    head = f"{'kind':12} " + " ".join(f"{short.get(c, c):>8}" for c in cols)
    lines = [head]
    for name, d in [*scores["by_kind"].items(), ("ALL", scores["overall"])]:
        cells = [f"{'-' if d[c] is None else d[c]:>8}" for c in cols]
        lines.append(f"{name:12} " + " ".join(cells))
    return "\n".join(lines)
