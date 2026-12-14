from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEV = set(yaml.safe_load((ROOT / "eval" / "split.yaml").read_text(encoding="utf-8"))["dev"])


def rows(run: str) -> list[dict[str, Any]]:
    p = ROOT / "out" / "eval" / run / "answers.jsonl"
    out = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
    return [r for r in out if r["qid"] in DEV and r.get("status") != "error"]


def live_calls(run: str, qid: str, repeat: int) -> tuple[int, int]:
    """(live retrieve steps, those that ran and were not refused) from the trace."""
    tag = qid if repeat == 0 else f"{qid}_r{repeat}"
    p = ROOT / "out" / "traces" / run / f"{tag}.jsonl"
    n = ran = 0
    for line in p.read_text(encoding="utf-8").splitlines():
        s = json.loads(line)
        if s["step"] == "retrieve" and s.get("spec", {}).get("route") == "live":
            n += 1
            ran += not str(s.get("error") or "").startswith("live budget used")
    return n, ran


def main(labels: list[str]) -> None:
    """Each arg is LABEL=run_r2,run_r1 where the runs hold dev answers; results from the
    claims json named by the stem in the LABEL part is out/results_claims_s3.json or the m6 one."""
    claims = {}
    for f in ("results_claims.json", "results_claims_s3.json"):
        p = ROOT / "out" / f
        if p.exists():
            claims |= json.loads(p.read_text(encoding="utf-8"))["answers"]
    print("| variant | n | mean claim fraction | binary at 0.7 | locators_valid | calls/answer "
          "| live calls/answer (ran) | wall s (R2+R1) |")
    print("|---|---|---|---|---|---|---|---|")
    for item in labels:
        name, _, rest = item.partition("=")
        runs = rest.split(",")  # run dir, claims label, per run: dir:label
        fr: list[float] = []
        loc: list[bool] = []
        calls = live = ran_n = n = 0
        wall = 0.0
        for spec in runs:
            run, _, lab = spec.partition(":")
            for r in rows(run):
                a = claims[lab].get(r["qid"])
                if a is None or a["fraction"] is None:
                    continue
                fr.append(a["fraction"])
                c = a["checks"].get("locators_valid")
                if c is not None:
                    loc.append(bool(c))
                n += 1
                calls += int(r["calls"])
                lv, rn = live_calls(run, r["qid"], int(r.get("repeat", 0)))
                live += lv
                ran_n += rn
            meta = json.loads((ROOT / "out" / "eval" / run / "run.json").read_text(encoding="utf-8"))
            wall += meta["wall_s"]
        binary = sum(f >= 0.7 for f in fr) / n
        wtxt = f"{wall:.0f}" if "m6" not in rest else "n/a (cached replay)"
        print(f"| {name} | {n} | {sum(fr) / n:.3f} | {binary:.3f} ({sum(f >= 0.7 for f in fr)}/{n}) "
              f"| {sum(loc)}/{len(loc)} | {calls / n:.2f} | {live / n:.2f} ({ran_n / n:.2f}) "
              f"| {wtxt} |")


if __name__ == "__main__":
    main(sys.argv[1:])
