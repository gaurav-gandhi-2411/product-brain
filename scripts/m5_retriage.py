from __future__ import annotations

import argparse
import json
from pathlib import Path

from brain import db, triage, triage2
from brain.agent import default_llm
from brain.live import investigator as inv_mod
from brain.redact import mask

# M5 demo (b): triage the same bug a second time against the db that now holds its live facts.
# The first numbers come from out/triage2_report.json, the second run is measured here.


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("bugs", nargs="+", help="bug ids that were live-investigated in the v2 run")
    ap.add_argument("--db", required=True, help="the temp db the v2 run wrote its live facts to")
    ap.add_argument("--out", default=str(db.ROOT / "out" / "m5_retriage.json"))
    args = ap.parse_args()
    first = {r["id"]: r for r in json.loads(
        (triage.OUT / "triage2_report.json").read_text(encoding="utf-8"))["rows"]}  # fmt: skip
    bugs = {b["id"]: b for b in json.loads(
        (db.ROOT / "eval" / "bugs.json").read_text(encoding="utf-8"))}  # fmt: skip
    res = []
    for bid in args.bugs:
        second = triage2.triage_bug(bugs[bid], args.db, default_llm("sonnet"),
                                    inv_mod.investigate, inv_mod.default_llm(), memory=True)  # fmt: skip
        a = first[bid]
        res.append({"id": bid, "first": {"label": a["predicted"], "live": a["live"],
                                         "counters": a["counters"]},
                    "second": {"label": second["predicted"], "live": second["live"],
                               "counters": second["counters"]},
                    "label_unchanged": a["predicted"] == second["predicted"]})  # fmt: skip
    Path(args.out).write_text(mask(json.dumps(res, indent=1)), encoding="utf-8")
    print(mask(json.dumps(res, indent=1)))


if __name__ == "__main__":
    main()
