"""Step B4: calibrate the judges on the filler-free calibration set, then (only if qwen passes)
write haiku-vs-qwen agreement on the claims of out/eval/fin2_full_r2 that the pre-check left open.

Gate, fixed before the run: qwen2.5:7b counts as a passing second judge only if accuracy >= 0.85
(claims_v3.PASS_ACCURACY). Writes out/final/judges_v3/calibration_v2.json and, on a pass,
out/final/judges_v3/qwen_v2_agreement.md/.json. No other result file is touched. The headline
stays haiku plus pre-check; the agreement is a line, not a vote.

Run: python scripts/run_calibration_v2.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from brain import claims, claims_v3, judge, score

CAL_PATH = score.EVAL_DIR / "calibration_claims_v2.yaml"
CAL_HASH = score.EVAL_DIR / "FROZEN_CALIB_CLAIMS_V2"
CAL_OUT = claims_v3.V3_DIR / "calibration_v2.json"
AGREE_STEM = claims_v3.V3_DIR / "qwen_v2_agreement"
RUN = ("full-clean@R2", "fin2_full_r2", "R2")


def agreement_line(
    verdicts: dict[str, list[str | None]], pre: list[str | None]
) -> dict[str, Any]:
    """Haiku vs qwen over claims the pre-check did not settle and both judges answered."""
    pairs = [
        (h == "yes", q == "yes")
        for h, q, p in zip(verdicts["haiku"], verdicts["qwen"], pre, strict=True)
        if p is None and h is not None and q is not None
    ]
    return {
        "n_claims": len(pre), "n_prechecked": sum(p is not None for p in pre),
        "n_compared": len(pairs), "kappa": claims.cohen_kappa_binary(pairs),
        "raw_agreement": claims.raw_agreement(pairs),
        "yes_haiku": sum(a for a, _ in pairs), "yes_qwen": sum(b for _, b in pairs),
    }  # fmt: skip


def main() -> None:
    t0 = time.time()
    calls0 = claims._log_len()
    qtext = {q["id"]: q["question"] for q in score.load_questions()}
    rep = claims_v3.run_calibration(
        judge.JUDGES3, qtext, path=CAL_PATH, hash_path=CAL_HASH, log=claims.main_log
    )
    CAL_OUT.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    cal_calls = claims._log_len() - calls0
    for j, v in rep["judges"].items():
        print(j, f"{v['accuracy']:.3f}", v["correct"], v["yes_rate_positives"],
              v["yes_rate_negatives"], v["unanswered"])  # fmt: skip
    print("calibration log lines", cal_calls, "wall", round(time.time() - t0, 1))
    if not rep["judges"]["qwen"]["passed"]:
        print("qwen below gate; stop")
        return
    t1 = time.time()
    c1 = claims._log_len()
    qs = score.load_questions()
    qmap = {q["id"]: q for q in qs}
    cdefs = claims.load_claims()
    lab, name, rel = RUN
    run = score.load_run(score.OUT, lab, name, rel, score.expected_for(qs, rel))
    pre = claims_v3.precheck_map([run], cdefs)
    skip = {
        j: {(lb, qid, i) for (lb, qid), ps in pre.items() for i, p in enumerate(ps) if p}
        for j in ("haiku", "qwen")
    }
    two = {"haiku": judge.JUDGES3["haiku"], "qwen": judge.JUDGES3["qwen"]}
    ver = claims.run_claim_judges([run], qmap, cdefs, two, {"haiku": 3, "qwen": 1},
                                  claims.main_log, skip)  # fmt: skip
    hv: list[str | None] = []
    qv: list[str | None] = []
    pv: list[str | None] = []
    for key in sorted(ver):
        hv += ver[key]["haiku"]
        qv += ver[key]["qwen"]
        pv += pre[key]
    res = agreement_line({"haiku": hv, "qwen": qv}, pv)
    res |= {"run": name, "calibration_sha256": rep["sha256"],
            "qwen_calibration_accuracy": rep["judges"]["qwen"]["accuracy"],
            "new_llm_log_lines": claims._log_len() - c1, "wall_s": round(time.time() - t1, 1)}  # fmt: skip
    AGREE_STEM.with_suffix(".json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    md = (
        "# qwen2.5:7b vs haiku on fin2_full_r2, agreement only\n\n"
        f"qwen passed the filler-free calibration ({res['qwen_calibration_accuracy']:.3f}, gate "
        f"{claims_v3.PASS_ACCURACY}). Claims the literal pre-check did not settle, both judges "
        f"answering: {res['n_compared']} of {res['n_claims']} ({res['n_prechecked']} pre-checked). "
        f"Cohen's kappa haiku vs qwen {res['kappa']}, raw agreement {res['raw_agreement']}. "
        f"Yes counts: haiku {res['yes_haiku']}, qwen {res['yes_qwen']}. The headline stays haiku "
        "plus pre-check; this is an agreement line, not a vote.\n"
    )
    AGREE_STEM.with_suffix(".md").write_text(md, encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
