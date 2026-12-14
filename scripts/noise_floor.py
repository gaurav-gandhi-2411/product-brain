from __future__ import annotations

"""Run-to-run noise floor between two runs on identical question ids.

Usage:
  python scripts/noise_floor.py --results out/final/results_X.json --a full@R2 --b full-rerun@R2
      [--dir-a out/eval/fin_full_r2 --dir-b out/eval/fin2_full_r2]

--results is a `brain rescore` json (same structure as out/final/results_final.json:
answers[config][qid] with `fraction`, `correct`, `claim_consensus`). The two dirs are only needed
for the text-identical count, which is read straight from answers.jsonl.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def load_answers(run_dir: Path) -> dict[str, dict[str, Any]]:
    """qid -> last row of answers.jsonl."""
    rows: dict[str, dict[str, Any]] = {}
    for line in (run_dir / "answers.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            rows[r["qid"]] = r
    return rows


def answer_text(row: dict[str, Any]) -> tuple[str, tuple[str, ...]]:
    """What the reader sees: the answer line and the claim texts."""
    return (row.get("answer_line") or "", tuple(c.get("text", "") for c in row.get("claims") or []))


def text_identical(dir_a: Path, dir_b: Path) -> dict[str, Any]:
    """Counts of answers whose line, and whose line plus claims, match between two run dirs."""
    a, b = load_answers(dir_a), load_answers(dir_b)
    ids = sorted(set(a) & set(b))
    line = sum(a[q].get("answer_line") == b[q].get("answer_line") for q in ids)
    full = sum(answer_text(a[q]) == answer_text(b[q]) for q in ids)
    return {"n_common": len(ids), "only_a": len(set(a) - set(b)), "only_b": len(set(b) - set(a)),
            "line_identical": line, "line_and_claims_identical": full}  # fmt: skip


def noise_floor(results: dict[str, Any], a: str, b: str) -> dict[str, Any]:
    """Flip count/rate of binary-correct and claim-fraction differences (b minus a)."""
    ra, rb = results["answers"][a], results["answers"][b]
    ids = sorted(set(ra) & set(rb))
    if not ids:
        raise SystemExit(f"no common question ids between {a} and {b}")
    flips = sum(bool(ra[q]["correct"]) != bool(rb[q]["correct"]) for q in ids)
    d = [rb[q]["fraction"] - ra[q]["fraction"] for q in ids]
    return {
        "a": a, "b": b, "n": len(ids),
        "flips": flips, "flip_rate": flips / len(ids),
        "mean_abs_fraction_diff": sum(abs(x) for x in d) / len(d),
        "mean_signed_delta": sum(d) / len(d),
        "mean_fraction_a": sum(ra[q]["fraction"] for q in ids) / len(ids),
        "mean_fraction_b": sum(rb[q]["fraction"] for q in ids) / len(ids),
    }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, help="rescore json holding both runs")
    p.add_argument("--a")
    p.add_argument("--b")
    p.add_argument("--dir-a", type=Path)
    p.add_argument("--dir-b", type=Path)
    args = p.parse_args(argv)
    out: dict[str, Any] = {}
    if args.results:
        if not (args.a and args.b):
            p.error("--results needs --a and --b")
        out["noise"] = noise_floor(json.loads(args.results.read_text(encoding="utf-8")),
                                   args.a, args.b)  # fmt: skip
    if args.dir_a and args.dir_b:
        out["text"] = text_identical(args.dir_a, args.dir_b)
    if not out:
        p.error("give --results/--a/--b and/or --dir-a/--dir-b")
    json.dump(out, sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
