"""Split the v2 to v3 change into its two causes, from the saved results (no judge calls).

For every config in out/final/judges_v3/results_{m6,final,dev}.json, the mean claim fraction and
the share of answers at >= 0.7 under
- v2: haiku and qwen, a split counts 0.5, every claim judged (the old method)
- haiku only: haiku's verdict on every claim, no pre-check (the vote of the one judge that
  passed calibration)
- v3: pre-check where it spoke, else haiku (the new method with this calibration outcome)
and the share of claims the pre-check settled, with its yes share. Writes decompose.md.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from brain import claims, claims_v3

DIR = ROOT / "out" / "final" / "judges_v3"
THR = claims.THRESHOLD


def haiku_only(a: dict[str, Any]) -> float | None:
    vs = [claims_v3.vote([v]) for v in a["verdicts"]["haiku"]]
    got = [v for v in vs if v is not None]
    return statistics.fmean(got) if got else None


def row(answers: dict[str, dict[str, Any]]) -> list[str]:
    cols: dict[str, list[float]] = {"v2": [], "h": [], "v3": []}
    pre = tot = pre_yes = 0
    for a in answers.values():
        for k, v in (("v2", a["v2"]["fraction"]), ("h", haiku_only(a)), ("v3", a["fraction"])):
            if v is not None:
                cols[k].append(float(v))
        tot += a["n_claims"]
        pre += a["n_prechecked"]
        pre_yes += sum(p == "yes" for p in a["precheck"])
    out = [str(len(cols["v3"]))]
    for k in ("v2", "h", "v3"):
        xs = cols[k]
        out.append(f"{statistics.fmean(xs):.3f} / {sum(x >= THR - 1e-9 for x in xs) / len(xs):.2f}")
    out.append(f"{pre}/{tot} ({pre_yes} yes)")
    return out


def main() -> None:
    L = ["# v2 to v3, split by cause", "",
         ("Cells: mean claim fraction / share of answers at >= 0.7, over all questions in scope "
          "of the run. v2 = haiku+qwen. haiku only = no pre-check. v3 = pre-check, else haiku. "
          "Computed from the saved results files by scripts/v3_decompose.py."), ""]  # fmt: skip
    for stem in ("m6", "final", "dev"):
        p = DIR / f"results_{stem}.json"
        if not p.exists():
            continue
        ans = json.loads(p.read_text(encoding="utf-8"))["answers"]
        L += [f"## {stem}", "", "| config | n | v2 | haiku only | v3 | pre-checked claims |",
              "|---|---|---|---|---|---|"]  # fmt: skip
        L += ["| " + " | ".join([lab, *row(a)]) + " |" for lab, a in ans.items()]
        L.append("")
    (DIR / "decompose.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
