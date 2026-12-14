"""Do the dev-fix revert decisions survive method v3? Reads out/final/judges_v3/results_dev.json.

Each variant is its R2 and R1 runs restricted to the dev split (39 questions). For each change the
paired difference per question (after minus before), its mean and a bootstrap 95% CI
(brain.claims.bootstrap_ci, 2000 resamples, seed 42) are given under v3 and under the old
haiku+qwen scoring (v2), which reproduces the figures in the worklog.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from brain import claims

SRC = ROOT / "out" / "final" / "judges_v3" / "results_dev.json"
DEST = ROOT / "out" / "final" / "judges_v3" / "dev_fixes.md"
# (name, label prefix, compared with, decision taken in step 3)
STEPS = [
    ("3a live budget vs baseline (m6, dev)", "3a", "base", "reverted at ff021f5"),
    ("fix 1 image call vs 3a", "f1", "3a", "reverted at 10d49c9"),
    ("fix 2 sub-questions vs 3a", "f2b", "3a", "reverted at 53e452c"),
]


def fractions(ans: dict[str, Any], prefix: str, which: str) -> dict[str, float]:
    """qid -> claim fraction over the dev questions of the R2 and R1 runs of one variant."""
    out: dict[str, float] = {}
    for rel in ("R2", "R1"):
        for qid, a in ans.get(f"{prefix}@{rel}", {}).items():
            if a["split"] != "dev":
                continue
            v = a["fraction"] if which == "v3" else a["v2"]["fraction"]
            if v is not None:
                out[qid] = float(v)
    return out


def compare(before: dict[str, float], after: dict[str, float]) -> dict[str, Any]:
    common = sorted(set(before) & set(after))
    diffs = [after[q] - before[q] for q in common]
    ci = claims.bootstrap_ci(diffs)
    return {
        "n": len(common), "before": statistics.fmean(before[q] for q in common),
        "after": statistics.fmean(after[q] for q in common),
        "diff": statistics.fmean(diffs), "ci": ci,
        "up": sum(d > 1e-9 for d in diffs), "down": sum(d < -1e-9 for d in diffs),
    }  # fmt: skip


def main() -> None:
    ans = json.loads(SRC.read_text(encoding="utf-8"))["answers"]
    L = ["# Dev fixes under scoring v3", "",
         ("Mean claim fraction on the 39 dev questions (R2 and R1 runs together). diff is after "
          "minus before, paired per question, with a bootstrap 95% CI over questions. v3 is the "
          "new method, v2 the old haiku+qwen scoring on the same answers."), ""]  # fmt: skip
    L += ["| change | decision then | scoring | n | before | after | diff [95% CI] | up / down |",
          "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for name, a, b, decision in STEPS:
        for which in ("v2", "v3"):
            c = compare(fractions(ans, b, which), fractions(ans, a, which))
            ci = c["ci"]
            L.append(f"| {name} | {decision} | {which} | {c['n']} | {c['before']:.3f} | "
                     f"{c['after']:.3f} | {c['diff']:+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}] | "
                     f"{c['up']} / {c['down']} |")  # fmt: skip
    L.append("")
    DEST.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
