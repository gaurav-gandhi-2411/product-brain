"""Paired comparison of two scored variants under method v3.

Reads a results json written by `brain rescore --method v3` (answers keyed `<label>@<release>`),
takes the questions of one split from the R2 and R1 runs of each variant, and gives the mean claim
fraction before and after, the mean paired difference (after minus before) with a bootstrap 95% CI
(brain.claims.bootstrap_ci, 2000 resamples, seed 42) and the up / down counts. Also lists the
per-question movers and the cost columns of the after runs when given their run dirs.

Usage: ea_compare.py SRC.json BEFORE_PREFIX AFTER_PREFIX SPLIT [--before-src OTHER.json]
       [--rels R2,R1] [--rundirs DIR,DIR] [--out FILE]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from brain import claims


def fractions(ans: dict[str, Any], prefix: str, split: str, rels: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for rel in rels:
        for qid, a in ans.get(f"{prefix}@{rel}", {}).items():
            if a["split"] == split and a["fraction"] is not None:
                out[qid] = float(a["fraction"])
    return out


def compare(before: dict[str, float], after: dict[str, float]) -> dict[str, Any]:
    common = sorted(set(before) & set(after))
    diffs = [after[q] - before[q] for q in common]
    return {
        "n": len(common), "before": statistics.fmean(before[q] for q in common),
        "after": statistics.fmean(after[q] for q in common),
        "diff": statistics.fmean(diffs), "ci": claims.bootstrap_ci(diffs),
        "up": sum(d > 1e-9 for d in diffs), "down": sum(d < -1e-9 for d in diffs),
        "moves": sorted((after[q] - before[q], q) for q in common),
    }  # fmt: skip


def cost(dirs: list[Path]) -> dict[str, float]:
    rows: list[dict[str, Any]] = []
    wall = 0.0
    for d in dirs:
        rows += [json.loads(x) for x in (d / "answers.jsonl").read_text("utf-8").splitlines()]
        wall += float(json.loads((d / "run.json").read_text("utf-8"))["wall_s"])
    n = len(rows)
    return {
        "n": n, "calls": sum(r.get("calls", 0) for r in rows) / n,
        "tokens_in": sum(r.get("tokens_in", 0) for r in rows) / n,
        "tokens_out": sum(r.get("tokens_out", 0) for r in rows) / n,
        "answer_wall_s": sum(r.get("wall_s", 0) for r in rows) / n,
        "anchor_items": sum(r.get("anchor_items", 0) for r in rows) / n,
        "run_wall_s": wall, "errors": sum(r.get("status") == "error" for r in rows),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("split")
    ap.add_argument("--before-src", default=None)
    ap.add_argument("--rels", default="R2,R1")
    ap.add_argument("--rundirs", default="")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rels = a.rels.split(",")
    after = json.loads(Path(a.src).read_text("utf-8"))["answers"]
    before = after if not a.before_src else json.loads(Path(a.before_src).read_text("utf-8"))["answers"]
    c = compare(fractions(before, a.before, a.split, rels), fractions(after, a.after, a.split, rels))
    ci = c["ci"]
    head = f"{a.after} vs {a.before}, split {a.split}, n={c['n']}"
    stats = (
        f"before {c['before']:.3f} after {c['after']:.3f} diff {c['diff']:+.3f} "
        f"[{ci[0]:+.3f}, {ci[1]:+.3f}] up/down {c['up']}/{c['down']}"
    )
    lines = [head, stats]
    lines.append("biggest drops: " + ", ".join(f"{q} {d:+.2f}" for d, q in c["moves"][:5]))
    lines.append("biggest gains: " + ", ".join(f"{q} {d:+.2f}" for d, q in c["moves"][::-1][:5]))
    if a.rundirs:
        dirs = [ROOT / "out" / "eval" / x for x in a.rundirs.split(",")]
        lines.append("cost " + json.dumps({k: round(v, 2) for k, v in cost(dirs).items()}))
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
