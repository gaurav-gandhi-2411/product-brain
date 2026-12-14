"""Claim scoring method v3: three judges, calibrated, plus a literal pre-check.

v2 (brain.claims) uses two judges, haiku and local qwen2.5:7b, and they agree poorly (claim
kappa 0.297). v3 changes three things and keeps v2 reproducible (`brain rescore` without
`--method v3` is unchanged).

1. A third judge from a third family, llama3.1:8b through local ollama. Same blind prompt as the
   other two (brain.claims.build_claim_prompt), same cache-on-disk scheme, no sight of the
   config or of the other judges.
2. Calibration. eval/calibration_claims.yaml (40 synthetic pairs, built by
   scripts/build_calibration_claims.py with seed 42, sha256 in eval/FROZEN_CALIB_CLAIMS) has 20
   answers that contain a gold claim and 20 that do not. Each judge answers all 40. A judge
   below PASS_ACCURACY (0.85) is dropped from the vote. A reply with no usable verdict counts as
   wrong. The result is written to out/final/judges_v3/calibration.json by `brain calibrate`.
3. Pre-check. Claims with a hard literal (HTTP status, enum, endpoint, setting name) are scored
   by brain.precheck (rules in its docstring) and do not go to the judges. When the pre-check is
   unsure the claim goes to the judges.

Vote on the remaining claims, over the judges that passed calibration and gave a verdict:
yes share above half is 1.0, below half 0.0, exactly half 0.5. So three judges give a majority,
two judges give 0.5 on a split (as in v2), one judge gives its own verdict, none gives None.
A pre-checked claim is 1.0 or 0.0. The answer fraction is the mean over claims with a value and
the answer counts as correct at THRESHOLD 0.7, as in v2.

Agreement. Fleiss' kappa over the judges that passed, and Cohen's kappa for every pair of
judges, both on judge-scored (not pre-checked) claims, and on the binary answer label of each
judge alone (its own share of yes over the same claims, >= 0.7).
"""

from __future__ import annotations

import itertools
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from brain import claims, judge, precheck, score

CALIB_PATH = score.EVAL_DIR / "calibration_claims.yaml"
CALIB_HASH_PATH = score.EVAL_DIR / "FROZEN_CALIB_CLAIMS"
V3_DIR = score.OUT / "final" / "judges_v3"
CALIB_REPORT = V3_DIR / "calibration.json"
PASS_ACCURACY = 0.85


# ---------- calibration ----------


def load_calibration(
    path: Path = CALIB_PATH, hash_path: Path = CALIB_HASH_PATH
) -> list[dict[str, Any]]:
    """The calibration items; refuses when the file no longer matches its recorded hash."""
    want = hash_path.read_text(encoding="utf-8").split()[0]
    got = claims.frozen_hash(path)
    if got != want:
        raise claims.ClaimsFrozenError(f"{path.name} hash {got} != {want}; refusing to calibrate")
    return list(yaml.safe_load(path.read_text(encoding="utf-8"))["items"])


def calibrate_judge(
    fn: judge.Judge, items: list[dict[str, Any]], qtext: dict[str, str]
) -> list[str | None]:
    """One verdict per item, in order, with the same prompt as real scoring."""
    return [
        claims.judge_claim(fn, claims.build_claim_prompt(qtext[it["qid"]], it["claim"], it["answer"]))
        for it in items
    ]


def calibration_stats(items: list[dict[str, Any]], verdicts: list[str | None]) -> dict[str, Any]:
    """Accuracy and yes-rates of one judge (or of the pre-check, with None for not covered)."""
    pos = [v for it, v in zip(items, verdicts, strict=True) if it["expected"] == "yes"]
    neg = [v for it, v in zip(items, verdicts, strict=True) if it["expected"] == "no"]
    ok = sum(v == it["expected"] for it, v in zip(items, verdicts, strict=True))
    by_type: dict[str, list[int]] = {}
    for it, v in zip(items, verdicts, strict=True):
        t = by_type.setdefault(it["type"], [0, 0])
        t[0] += v == it["expected"]
        t[1] += 1
    return {
        "n": len(items), "correct": ok, "accuracy": ok / len(items),
        "unanswered": sum(v is None for v in verdicts),
        "yes_rate_positives": sum(v == "yes" for v in pos) / len(pos),
        "yes_rate_negatives": sum(v == "yes" for v in neg) / len(neg),
        "by_type": {k: v for k, v in by_type.items()},
        "passed": ok / len(items) >= PASS_ACCURACY,
    }  # fmt: skip


def precheck_calibration(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Pre-check on the calibration pairs: coverage and accuracy on the covered ones."""
    got = [precheck.precheck(it["claim"], it["answer"]) for it in items]
    cov = [(it, g) for it, g in zip(items, got, strict=True) if g is not None]
    ok = sum(g == it["expected"] for it, g in cov)
    wrong = [it["id"] for it, g in cov if g != it["expected"]]
    return {
        "n": len(items), "covered": len(cov), "correct_of_covered": ok,
        "accuracy_of_covered": ok / len(cov) if cov else None, "wrong_ids": wrong,
        "verdicts": got,
    }  # fmt: skip


def run_calibration(
    judges: dict[str, judge.Judge],
    qtext: dict[str, str],
    path: Path = CALIB_PATH,
    hash_path: Path = CALIB_HASH_PATH,
    log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Calibrate every judge one after the other (one local model on the GPU at a time)."""
    items = load_calibration(path, hash_path)
    t0 = time.time()
    out: dict[str, Any] = {"sha256": claims.frozen_hash(path), "pass_accuracy": PASS_ACCURACY,
                           "judges": {}}  # fmt: skip
    for name, fn in judges.items():
        v = calibrate_judge(fn, items, qtext)
        out["judges"][name] = calibration_stats(items, v) | {"verdicts": v}
        if log:
            log(f"calibration {name}: {out['judges'][name]['accuracy']:.3f}")
    out["precheck"] = precheck_calibration(items)
    out["item_ids"] = [it["id"] for it in items]
    out["wall_s"] = round(time.time() - t0, 1)
    out["passing"] = [n for n, s in out["judges"].items() if s["passed"]]
    return out


def passing_judges(report: dict[str, Any]) -> list[str]:
    return list(report["passing"])


# ---------- vote and agreement ----------


def vote(vs: list[str | None]) -> float | None:
    """yes share above half 1.0, below half 0.0, exactly half 0.5; None without a verdict."""
    got = [v for v in vs if v is not None]
    if not got:
        return None
    y = sum(v == "yes" for v in got)
    return 1.0 if 2 * y > len(got) else (0.0 if 2 * y < len(got) else 0.5)


def fleiss_kappa(rows: list[list[int]]) -> float | None:
    """Fleiss' kappa for items rated by a fixed number of raters; rows are category counts."""
    n_items = len(rows)
    if n_items == 0:
        return None
    n = sum(rows[0])
    if n < 2 or any(sum(r) != n for r in rows):
        return None
    cats = len(rows[0])
    p_cat = [sum(r[j] for r in rows) / (n_items * n) for j in range(cats)]
    p_i = [(sum(c * c for c in r) - n) / (n * (n - 1)) for r in rows]
    po = sum(p_i) / n_items
    pe = sum(p * p for p in p_cat)
    return None if pe >= 1.0 else round((po - pe) / (1 - pe), 3)


def answer_result_v3(
    per: dict[str, list[str | None]], pre: list[str | None], passing: list[str]
) -> dict[str, Any]:
    """v3 scores of one answer. per: judge -> verdict per claim; pre: pre-check per claim."""
    n = len(pre)
    cons: list[float | None] = []
    for i in range(n):
        if pre[i] is not None:
            cons.append(1.0 if pre[i] == "yes" else 0.0)
        else:
            cons.append(vote([per[j][i] for j in passing if j in per]))
    frac = claims.mean_or_none([c for c in cons if c is not None])
    scored = [i for i in range(n) if pre[i] is None]
    jf = {j: claims.judge_fraction([per[j][i] for i in scored]) for j in per}
    return {
        "n_claims": n, "n_prechecked": sum(p is not None for p in pre),
        "n_judged": sum(c is not None for c in cons), "n_disputed": sum(c == 0.5 for c in cons),
        "consensus": cons, "fraction": frac, "correct": claims.is_correct(frac),
        "judge_fraction": jf, "judge_correct": {j: claims.is_correct(v) for j, v in jf.items()},
        "verdicts": per, "precheck": pre,
    }  # fmt: skip


def agreement_v3(
    results: dict[str, dict[str, dict[str, Any]]], judges: list[str], passing: list[str]
) -> dict[str, Any]:
    """Fleiss over the passing judges and Cohen for every pair, claim and answer level."""
    claim_items: list[dict[str, bool]] = []
    ans_items: list[dict[str, bool]] = []
    for per in results.values():
        for r in per.values():
            for i, p in enumerate(r["precheck"]):
                if p is not None:
                    continue
                vs = {j: r["verdicts"][j][i] for j in judges if j in r["verdicts"]}
                if all(v is not None for v in vs.values()):
                    claim_items.append({j: v == "yes" for j, v in vs.items()})
            ac = {j: r["judge_correct"].get(j) for j in judges}
            if all(v is not None for v in ac.values()):
                ans_items.append({j: bool(v) for j, v in ac.items()})

    def block(items: list[dict[str, bool]]) -> dict[str, Any]:
        pw = {
            f"{a}-{b}": {
                "kappa": claims.cohen_kappa_binary([(x[a], x[b]) for x in items]),
                "raw": claims.raw_agreement([(x[a], x[b]) for x in items]),
            }
            for a, b in itertools.combinations(judges, 2)
        }
        rows = [[sum(x[j] for j in passing), sum(not x[j] for j in passing)] for x in items]
        rows_all = [[sum(x[j] for j in judges), sum(not x[j] for j in judges)] for x in items]
        return {"n": len(items), "fleiss_passing": fleiss_kappa(rows) if len(passing) > 1 else None,
                "fleiss_all": fleiss_kappa(rows_all),
                "pairwise": pw, "yes": {j: sum(x[j] for x in items) for j in judges}}  # fmt: skip

    return {"claim": block(claim_items), "answer": block(ans_items), "passing": passing}


# ---------- the run ----------


def precheck_map(
    runs: list[score.RunData], claim_defs: dict[str, dict[str, Any]]
) -> dict[tuple[str, str], list[str | None]]:
    """(label, qid) -> pre-check verdict per claim."""
    out: dict[tuple[str, str], list[str | None]] = {}
    for r in runs:
        if not r.usable:
            continue
        for qid, row in r.rows.items():
            if qid in claim_defs:
                text = score.answer_text(row)
                out[(r.label, qid)] = [precheck.precheck(c, text) for c in claim_defs[qid]["claims"]]
    return out


def rescore_v3(
    run_specs: list[tuple[str, str, str]],
    baseline: str,
    out_dir: Path = score.OUT,
    judges: dict[str, judge.Judge] | None = None,
    report: dict[str, Any] | None = None,
    claims_path: Path = claims.CLAIMS_PATH,
    hash_path: Path = claims.HASH_PATH,
    combine_label: str | None = None,
    combine_parts: list[str] | None = None,
    workers: dict[str, int] | None = None,
    stem: str = "judges_v3/results",
    log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Score every run with v3 and with v2 (haiku+qwen) side by side; write <stem>.md/.json."""
    sha = claims.verify_frozen(claims_path, hash_path)
    report = report if report is not None else json.loads(CALIB_REPORT.read_text(encoding="utf-8"))
    passing = passing_judges(report)
    t0 = time.time()
    calls_before = claims._log_len()
    judges = judges or judge.JUDGES3
    qs = score.load_questions()
    qmap = {q["id"]: q for q in qs}
    splits = score.load_split()
    cdefs = claims.load_claims(claims_path)
    kinds = {q: cdefs[q]["kind"] for q in cdefs}
    runs = [score.load_run(out_dir, lab, nm, rel, score.expected_for(qs, rel))
            for lab, nm, rel in run_specs]  # fmt: skip
    pre = precheck_map(runs, cdefs)
    need = dict(judges)  # a dropped judge is still run, for the agreement tables only
    skip = {
        j: {(lab, qid, i) for (lab, qid), ps in pre.items() for i, p in enumerate(ps) if p}
        for j in need if j not in ("haiku", "qwen")
    }
    # llama runs after the others: qwen and llama share the one local GPU, and calling both at
    # once makes ollama swap models on every call (about 10 s a call instead of about 1.5 s)
    first = {j: f for j, f in need.items() if j != "llama"}
    verdicts = claims.run_claim_judges(runs, qmap, cdefs, first, workers, log, skip)
    if "llama" in need and (workers or {}).get("llama", 1) > 0:  # 0 workers: skip llama
        more = claims.run_claim_judges(runs, qmap, cdefs, {"llama": need["llama"]}, workers, log,
                                       skip)  # fmt: skip
        for k, per in more.items():
            verdicts[k]["llama"] = per["llama"]
    res3: dict[str, dict[str, dict[str, Any]]] = {}
    res2: dict[str, dict[str, dict[str, Any]]] = {}
    dets: dict[str, dict[str, dict[str, bool | None]]] = {}
    for r in runs:
        res3[r.label], res2[r.label], dets[r.label] = {}, {}, {}
        for qid in r.rows if r.usable else []:
            if qid not in cdefs:
                continue
            per = verdicts[(r.label, qid)]
            res3[r.label][qid] = answer_result_v3(per, pre[(r.label, qid)], passing)
            res2[r.label][qid] = claims.answer_result(
                {j: per[j] for j in ("haiku", "qwen")}
            )
            dets[r.label][qid] = claims.det_checks(
                qmap[qid], kinds[qid], cdefs[qid]["claims"], score.answer_text(r.rows[qid]),
                r.det.get(qid),
            )  # fmt: skip
    if combine_label and combine_parts:
        parts = [p for p in combine_parts if p in res3]
        for res in (res3, res2, dets):
            res[combine_label] = {q: v for p in parts for q, v in res[p].items()}
    out: dict[str, Any] = {
        "method": "claim-level v3", "claims_sha256": sha, "calibration": report,
        "passing": passing, "baseline": baseline, "threshold": claims.THRESHOLD,
        "bootstrap": {"resamples": claims.BOOT_N, "seed": claims.BOOT_SEED},
    }  # fmt: skip
    for key, res in (("v3", res3), ("v2_haiku_qwen", res2)):
        base_rel = next(r.release for r in runs if r.label == baseline)
        out[key] = {
            "summaries": {lab: claims.config_summary(x, kinds, splits) for lab, x in res.items()},
            "mcnemar": {
                r.label: claims.paired(res[baseline], res[r.label])
                for r in runs if r.label != baseline and r.release == base_rel and r.usable
            },
        }  # fmt: skip
    real = {k: v for k, v in res3.items() if k != combine_label}
    out["agreement_v3"] = agreement_v3(real, sorted(verdicts_judges(verdicts)), passing)
    out["agreement_v2"] = claims.agreement({k: v for k, v in res2.items() if k != combine_label})
    n_pre = sum(r["n_prechecked"] for x in real.values() for r in x.values())
    n_all = sum(r["n_claims"] for x in real.values() for r in x.values())
    out["precheck"] = precheck_vs_judges(real) | {"claims": n_all, "prechecked": n_pre}
    out["answers"] = {
        lab: {
            q: {k: v for k, v in r.items() if k != "consensus"} | {
                "claim_consensus": r["consensus"], "kind": kinds[q], "split": splits.get(q),
                "checks": dets[lab][q],
                "v2": {k: res2[lab][q][k] for k in ("fraction", "correct")},
            }
            for q, r in res.items()
        }
        for lab, res in res3.items()
    }  # fmt: skip
    out["wall_s"] = round(time.time() - t0, 1)
    out["new_llm_calls"] = claims._log_len() - calls_before
    dest = out_dir / f"{stem}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1), encoding="utf-8")
    dest.with_suffix(".md").write_text(render_v3(out), encoding="utf-8")
    return out


def verdicts_judges(verdicts: claims.Verdicts) -> set[str]:
    return {j for per in verdicts.values() for j in per}


def precheck_vs_judges(results: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Where the pre-check spoke and haiku and qwen agreed, how often the two sides agree."""
    cov = agree = 0
    yes = no = 0
    for per in results.values():
        for r in per.values():
            h, q = r["verdicts"]["haiku"], r["verdicts"]["qwen"]
            for i, p in enumerate(r["precheck"]):
                if p is None:
                    continue
                yes += p == "yes"
                no += p == "no"
                if h[i] is not None and h[i] == q[i]:
                    cov += 1
                    agree += h[i] == p
    return {"verdict_yes": yes, "verdict_no": no, "judges_agree_n": cov,
            "precheck_matches_both_judges": agree}  # fmt: skip


def _ci(v: float | None, ci: tuple[float, float] | None) -> str:
    return "-" if v is None or ci is None else f"{v:.2f} [{ci[0]:.2f}, {ci[1]:.2f}]"


def _k(x: float | None) -> str:
    return "-" if x is None else f"{x:.3f}"


def render_v3(s: dict[str, Any]) -> str:
    """Markdown report for one rescore_v3 output."""
    cal = s["calibration"]
    L = [
        "# Claim-level scoring, method v3 (calibrated three-judge vote plus literal pre-check)",
        "",
        (f"Claims file sha256 {s['claims_sha256'][:12]}, calibration file sha256 "
        f"{cal['sha256'][:12]}. Judges that passed calibration (accuracy >= "
        f"{cal['pass_accuracy']}): {', '.join(s['passing']) or 'none'}. Rules are in the "
        "docstrings of brain/claims_v3.py and brain/precheck.py. The v2 columns are the old "
        "method (haiku and qwen, split counts 0.5) on the same answers."),
        "",
        "## Calibration",
        "",
        score.md_table(
            ["judge", "accuracy", "yes on positives", "yes on negatives", "unanswered", "passed"],
            [[j, f"{v['accuracy']:.3f} ({v['correct']}/{v['n']})",
              f"{v['yes_rate_positives']:.2f}", f"{v['yes_rate_negatives']:.2f}",
              str(v["unanswered"]), "yes" if v["passed"] else "DROPPED"]
             for j, v in cal["judges"].items()],
        ),
        "",
    ]  # fmt: skip
    for split, title in (("all", "All questions in scope"), ("test", "Test split"),
                         ("dev", "Dev split")):  # fmt: skip
        rows = []
        for lab, x in s["v3"]["summaries"].items():
            a, b = x[split], s["v2_haiku_qwen"]["summaries"][lab][split]
            rows.append([lab, str(a["n"]), _ci(a["acc_binary"], a["acc_binary_ci"]),
                         _ci(a["acc_fraction"], a["acc_fraction_ci"]),
                         _ci(b["acc_binary"], b["acc_binary_ci"]),
                         _ci(b["acc_fraction"], b["acc_fraction_ci"])])  # fmt: skip
        L += [f"## {title}", "", score.md_table(
            ["config", "n", "v3 binary", "v3 claim fraction", "v2 binary", "v2 claim fraction"],
            rows), ""]  # fmt: skip
    L += ["## Ablations against " + s["baseline"], ""]
    rows = []
    for lab, c in s["v3"]["mcnemar"].items():
        c2 = s["v2_haiku_qwen"]["mcnemar"][lab]
        rows.append([lab, str(c["n"]), f"{c['full_only']} lost / {c['ablated_only']} won",
                     f"{c['p']:.3f}", f"{c2['full_only']} lost / {c2['ablated_only']} won",
                     f"{c2['p']:.3f}"])  # fmt: skip
    L += [score.md_table(["config", "n", "v3 flips", "v3 McNemar p", "v2 flips", "v2 McNemar p"],
                         rows), ""]  # fmt: skip
    a3, a2 = s["agreement_v3"], s["agreement_v2"]
    L += ["## Agreement", "",
          (f"Judge-scored claims only (pre-checked ones excluded): claims with every judge "
           f"answering {a3['claim']['n']}, answers {a3['answer']['n']}."), ""]  # fmt: skip
    rows = []
    for unit in ("claim", "answer"):
        b = a3[unit]
        rows.append([f"v3 {unit}", str(b["n"]), _k(b["fleiss_passing"]), _k(b["fleiss_all"]),
                     "; ".join(f"{k} {_k(v['kappa'])}" for k, v in b["pairwise"].items())])  # fmt: skip
    rows.append(["v2 claim (haiku, qwen, all claims)", str(a2["claim_pairs"]), "-", "-",
                 f"haiku-qwen {_k(a2['claim_kappa'])}"])  # fmt: skip
    rows.append(["v2 answer (haiku, qwen)", str(a2["answer_pairs"]), "-", "-",
                 f"haiku-qwen {_k(a2['answer_kappa'])}"])  # fmt: skip
    L += [score.md_table(["unit", "n", f"Fleiss passing ({', '.join(a3['passing'])})", "Fleiss all judges", "Cohen pairs"], rows),
          ""]  # fmt: skip
    p = s["precheck"]
    L += ["## Pre-check", "",
          (f"{p['prechecked']} of {p['claims']} claims scored by literals ({p['verdict_yes']} yes, "
           f"{p['verdict_no']} no). Where haiku and qwen agreed with each other "
           f"({p['judges_agree_n']}), the pre-check matched them {p['precheck_matches_both_judges']} "
           "times."), ""]  # fmt: skip
    pc = cal["precheck"]
    L += [(f"On the calibration set it covers {pc['covered']} of {pc['n']} pairs and is right on "
          f"{pc['correct_of_covered']} of those (wrong: {', '.join(pc['wrong_ids']) or 'none'})."),
          "", (f"Rescoring wall {s['wall_s']} s; new LLM log lines {s['new_llm_calls']} (cached "
          "calls also log a line)."), ""]  # fmt: skip
    return "\n".join(L)
