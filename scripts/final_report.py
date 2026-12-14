# ruff: noqa: ISC004  (report text is built from wrapped string literals inside lists)
from __future__ import annotations

"""Build out/final/results_final.md and .json from a `brain rescore --method v3` json.

Usage: python scripts/final_report.py [--results out/final/judges_v3/results_a4.json]

Reference is full-clean@R2 (run fin2_full_r2: fresh samples, learned db, one invocation). Every
delta is a paired difference over the questions both configs answered (paired by question id).
Bootstrap: 2000 resamples of the questions, seed 42 (brain.claims.bootstrap_ci). McNemar: exact
two-sided on the binary label (brain.claims.paired). Noise floor: scripts/noise_floor.py.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import noise_floor as nf

from brain import claims, runnotes, score

REF = "full-clean@R2"
# (label in the rescore json, run dir, table name, release)
ROWS = [
    ("full-clean@R2", "fin2_full_r2", "full (clean reference)"),
    ("full-prelearn@R2", "fin2_full_prelearn_r2", "full-prelearn (no memory facts)"),
    ("no-memory@R2", "fin_nomem_r2", "no-memory (learned db)"),
    ("no-graph@R2", "fin_nograph_r2", "no-graph"),
    ("no-live-mem@R2", "fin_nolive_r2", "no-live-with-memory"),
    ("no-live-clean@R2", "fin2_nolive_clean_r2", "no-live-clean (replay of m6)"),
    ("no-live-fresh@R2", "fin2_nolive_fresh_r2", "no-live-fresh"),
    ("learn-pass@R2", "fin_p1_r2", "learn pass"),
    ("full-old@R2", "fin_full_r2", "full-old (earlier reference, mixed rows)"),
    ("full@R1", "fin_full_r1", "full@R1"),
    ("learn-pass@R1", "fin_p1_r1", "learn pass@R1"),
]
NOISE_SAME = [  # same condition, only the model samples differ
    ("full-old@R2", "full-clean@R2", "full, earlier reference vs clean reference"),
    ("m6-nolive@R2", "no-live-fresh@R2", "no-live, m6 run vs fresh sample"),
]
NOISE_DB = [
    (
        "full-clean@R2",
        "full-prelearn@R2",
        "full, learned db vs db without memory facts (different db, memory effect, not noise)",
    )
]
NOISE_SANITY = [("m6-nolive@R2", "no-live-clean@R2", "no-live, m6 run vs its exact replay")]


def f2(x: float | None) -> str:
    return "-" if x is None else f"{x:.2f}"


def ci(v: float | None, c: tuple[float, float] | list[float] | None) -> str:
    return "-" if v is None or c is None else f"{v:.2f} [{c[0]:.2f}, {c[1]:.2f}]"


def load_rows(name: str) -> dict[str, dict[str, Any]]:
    """qid -> answer row (repeat 0, no errors) of one run dir."""
    out: dict[str, dict[str, Any]] = {}
    for line in (score.OUT / "eval" / name / "answers.jsonl").read_text("utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("repeat", 0) == 0 and r.get("status") != "error":
                out[r["qid"]] = r
    return out


def cost(name: str) -> dict[str, Any]:
    rows = list(load_rows(name).values())
    n = len(rows) or 1
    return {"n": len(rows), "calls": sum(r.get("calls", 0) for r in rows) / n,
            "tokens_in": sum(r.get("tokens_in", 0) for r in rows) / n,
            "tokens_out": sum(r.get("tokens_out", 0) for r in rows) / n,
            "wall_s": sum(r.get("wall_s", 0.0) for r in rows) / n}  # fmt: skip


def delta(a: dict[str, Any], b: dict[str, Any], key: str = "fraction") -> dict[str, Any]:
    """b minus a, paired over common questions: mean, bootstrap CI, up/down counts."""
    ids = sorted(q for q in set(a) & set(b) if a[q][key] is not None and b[q][key] is not None)
    d = [float(b[q][key]) - float(a[q][key]) for q in ids]
    m = sum(d) / len(d) if d else None
    return {"n": len(ids), "mean": m, "ci": claims.bootstrap_ci(d), "up": sum(x > 0 for x in d),
            "down": sum(x < 0 for x in d)}  # fmt: skip


def v2_view(ans: dict[str, Any]) -> dict[str, Any]:
    return {q: {"fraction": r["v2"]["fraction"], "correct": r["v2"]["correct"]}
            for q, r in ans.items()}  # fmt: skip


def summ(ans: dict[str, Any], kinds: dict[str, str], splits: dict[str, str]) -> dict[str, Any]:
    return claims.config_summary(ans, kinds, splits)


def _pair_ci(res: dict[str, Any], a: str, b: str) -> tuple[float, float] | None:
    """95% bootstrap CI of the paired signed fraction difference (b minus a)."""
    ra, rb = res["answers"][a], res["answers"][b]
    return claims.bootstrap_ci(
        [rb[q]["fraction"] - ra[q]["fraction"] for q in sorted(set(ra) & set(rb))]
    )


def noise_pairs(res: dict[str, Any], pairs: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
    out = []
    v2res = {"answers": {lab: v2_view(a) for lab, a in res["answers"].items()}}
    for a, b, why in pairs:
        n3 = nf.noise_floor(res, a, b) | {"ci": _pair_ci(res, a, b)}
        n2 = nf.noise_floor(v2res, a, b) | {"ci": _pair_ci(v2res, a, b)}
        out.append({"why": why, "v3": n3, "v2": n2})
    return out


def text_counts(a: str, b: str) -> dict[str, Any]:
    return nf.text_identical(score.OUT / "eval" / a, score.OUT / "eval" / b)


def run_of(label: str) -> str:
    table = {lab: nm for lab, nm, _ in ROWS}
    table.update({"m6-nolive@R2": "m6_r2_nolive"})
    return table[label]


def build(res: dict[str, Any]) -> dict[str, Any]:
    A = res["answers"]
    kinds = {q: r["kind"] for a in A.values() for q, r in a.items()}
    splits = {q: r["split"] for a in A.values() for q, r in a.items()}
    out: dict[str, Any] = {"reference": REF, "bootstrap": res["bootstrap"], "rows": [],
                           "calibration": res["calibration"]["judges"], "passing": res["passing"],
                           "precheck": res["precheck"]}  # fmt: skip
    notes = {}
    for lab, name, disp in ROWS:
        if lab not in A:
            continue
        facts = runnotes.run_facts(score.OUT, name)
        notes[name] = runnotes.run_note(name, facts)
        s3 = summ(A[lab], kinds, splits)
        s2 = summ(v2_view(A[lab]), kinds, splits)
        same_q = set(A[lab]) <= set(A[REF])
        row: dict[str, Any] = {"label": lab, "run": name, "name": disp, "s3": s3, "s2": s2,
                               "cost": cost(name), "facts": facts,
                               "comparable": not notes[name].endswith("not comparable.")}  # fmt: skip
        pc = [(r["n_prechecked"], r["n_claims"]) for r in A[lab].values()]
        row["precheck_cov"] = [sum(a for a, _ in pc), sum(b for _, b in pc)]
        if lab != REF and same_q:
            row["d3"] = delta(A[REF], A[lab])
            row["d2"] = delta(v2_view(A[REF]), v2_view(A[lab]))
            row["mc3"] = claims.paired(A[REF], A[lab])
            row["mc2"] = claims.paired(v2_view(A[REF]), v2_view(A[lab]))
        out["rows"].append(row)
    out["notes"] = notes
    # all-67 where both releases exist
    out["all67"] = {}
    for tag, parts in (
        ("full (earlier reference R2 + R1)", ("full-old@R2", "full@R1")),
        ("learn pass R2 + R1", ("learn-pass@R2", "learn-pass@R1")),
    ):
        if all(p in A for p in parts):
            comb = {q: r for p in parts for q, r in A[p].items()}
            out["all67"][tag] = {"s3": summ(comb, kinds, splits),
                                 "s2": summ(v2_view(comb), kinds, splits)}  # fmt: skip
    out["noise_same"] = noise_pairs(res, NOISE_SAME)
    out["noise_db"] = noise_pairs(res, NOISE_DB)
    out["noise_sanity"] = noise_pairs(res, NOISE_SANITY)
    for grp, pairs in (("noise_same", NOISE_SAME), ("noise_db", NOISE_DB),
                       ("noise_sanity", NOISE_SANITY)):  # fmt: skip
        for rec, (a, b, _) in zip(out[grp], pairs, strict=True):
            rec["text"] = text_counts(run_of(a), run_of(b))
    out["noise_bound"] = max((r["v3"]["ci"][1] - r["v3"]["ci"][0]) / 2 for r in out["noise_same"])
    out["noise_bound_v2"] = max(
        (r["v2"]["ci"][1] - r["v2"]["ci"][0]) / 2 for r in out["noise_same"]
    )
    # earlier ablation figures: against the older mixed reference
    old: dict[str, Any] = {}
    for lab in ("no-memory@R2", "no-graph@R2", "no-live-mem@R2", "learn-pass@R2"):
        if lab in A and "full-old@R2" in A:
            old[lab] = {"d3": delta(A["full-old@R2"], A[lab]),
                        "mc3": claims.paired(A["full-old@R2"], A[lab]),
                        "mc2": claims.paired(v2_view(A["full-old@R2"]), v2_view(A[lab]))}  # fmt: skip
    out["vs_old_reference"] = old
    out["kinds"] = sorted(set(kinds.values()))
    out["by_kind_n"] = {k: sum(1 for q in A[REF] if kinds[q] == k) for k in out["kinds"]}
    return out


def verdict(row: dict[str, Any], bound: float) -> str:
    """Plain sentence on one ablation row, from the delta CI and the noise bound."""
    d, mc = row["d3"], row["mc3"]
    lo, hi = d["ci"]
    pts = f"claim fraction {d['mean']:+.3f} [{lo:+.3f}, {hi:+.3f}], binary {mc['full_only']} lost "
    pts += f"/ {mc['ablated_only']} won, McNemar p {mc['p']:.3f}"
    if lo <= 0 <= hi:
        tail = "no detectable effect (the interval includes 0)"
        if abs(d["mean"]) <= bound:
            tail += f" and the delta is within the same-condition noise ({bound:.3f})"
    elif abs(d["mean"]) <= bound:
        tail = (f"the interval excludes 0 but the delta is within the same-condition noise "
                f"({bound:.3f}), so it is not distinguishable from sampling noise")  # fmt: skip
    else:
        tail = (f"the interval excludes 0 and the delta is larger than the same-condition "
                f"noise ({bound:.3f}): a detectable difference at this n, but it is one of seven "
                "unadjusted comparisons and its interval ends close to 0")  # fmt: skip
    return f"- {row['name']} ({row['run']}): {pts}; {tail}."


def render(o: dict[str, Any], res: dict[str, Any]) -> str:
    L: list[str] = []
    cal = o["calibration"]
    L += ["# Evaluation results, claim-level scoring v3 (headline) with v2 beside it", "",
          (f"Headline method is v3: a literal pre-check (brain/precheck.py) plus the judges that "
           f"passed calibration at 85% ({', '.join(o['passing'])}); qwen and llama were dropped. "
           "v2 (haiku and qwen, split counts 0.5) is shown beside it on the same answers. Pointers: "
           "out/results.md is the v1 method (whole-answer judge consensus), "
           "out/results_claims.md is v2 on the M6 runs. The rescore json behind this file is "
           "out/final/judges_v3/results_a4.json (reproduce with `scripts/run_judges_v3.sh a4` "
           "then `python scripts/final_report.py`). Earlier v3 runs on the older sets are "
           "out/final/judges_v3/results_final.md and results_m6.md."), "",
          ("An answer is correct when its claim fraction is >= 0.7. This is LLM-judged against "
           "frozen claims, not ground truth. Absolute levels depend on one judge (haiku) that "
           "was checked on a 40-pair synthetic set."), "",
          f"Reference for every delta: {REF} (run fin2_full_r2, fresh samples, learned db, one "
          "invocation). Deltas are paired by question; CI = 95% bootstrap of the paired "
          f"differences ({o['bootstrap']['resamples']} resamples, seed {o['bootstrap']['seed']}); "
          "McNemar is the exact two-sided test on the binary label. Rows with other questions "
          "(R1) have no paired delta.", ""]  # fmt: skip
    L += [
        "## Judge calibration",
        "",
        score.md_table(
            ["judge", "accuracy", "yes on 20 positives", "yes on 20 negatives", "passed"],
            [
                [
                    j,
                    f"{v['accuracy']:.3f} ({v['correct']}/{v['n']})",
                    f"{v['yes_rate_positives']:.2f}",
                    f"{v['yes_rate_negatives']:.2f}",
                    "yes" if v["passed"] else "dropped",
                ]
                for j, v in cal.items()
            ],
        ),
        "",
        "Source: out/final/judges_v3/calibration.json, set eval/calibration_claims.yaml.",
        "",
    ]
    p = o["precheck"]
    cov = [(r["name"], *r["precheck_cov"]) for r in o["rows"]]
    L += ["## Deterministic pre-check coverage", "",
          (f"Over all {p['claims']} claim-answer pairs scored in this rescore (every run incl. "
           f"the m6 runs) the pre-check settled {p['prechecked']} "
           f"({p['verdict_yes']} yes, {p['verdict_no']} no); where haiku and qwen agreed "
           f"({p['judges_agree_n']}) it matched them {p['precheck_matches_both_judges']} times."),
          "", score.md_table(["config", "pre-checked", "claims", "share"],
                             [[n, str(a), str(b), f"{a / b:.2f}" if b else "-"]
                              for n, a, b in cov]), ""]  # fmt: skip
    # main table
    L += ["## Accuracy per config, all questions in scope", ""]
    hdr = [
        "config",
        "run",
        "n",
        "v3 claim fraction [95% CI]",
        "v3 binary",
        "delta fraction vs ref [95% CI]",
        "up/down",
        "McNemar: lost/won, p",
        "v2 claim fraction",
        "v2 delta [CI]",
    ]
    rows = []
    for r in o["rows"]:
        a, b = r["s3"]["all"], r["s2"]["all"]
        d3, d2, mc = r.get("d3"), r.get("d2"), r.get("mc3")
        rows.append(
            [
                r["name"],
                r["run"],
                str(a["n"]),
                ci(a["acc_fraction"], a["acc_fraction_ci"]),
                ci(a["acc_binary"], a["acc_binary_ci"]),
                f"{d3['mean']:+.3f} [{d3['ci'][0]:+.3f}, {d3['ci'][1]:+.3f}]" if d3 else "n/a",
                f"{d3['up']}/{d3['down']}" if d3 else "-",
                f"{mc['full_only']}/{mc['ablated_only']}, p={mc['p']:.3f}" if mc else "n/a",
                ci(b["acc_fraction"], b["acc_fraction_ci"]),
                f"{d2['mean']:+.3f} [{d2['ci'][0]:+.3f}, {d2['ci'][1]:+.3f}]" if d2 else "n/a",
            ]
        )
    L += [score.md_table(hdr, rows), "",
          ("lost/won in the McNemar column: questions the reference got right and the config "
           "wrong / the reverse. up/down: questions where the config's claim fraction is higher / "
           "lower than the reference. n/a: different questions (R1) or the reference itself. "
           "v2 binary: " + "; ".join(f"{r['name']} {ci(r['s2']['all']['acc_binary'], r['s2']['all']['acc_binary_ci'])}"
                                     for r in o["rows"]) + "."), ""]  # fmt: skip
    L += ["## Test split (headline) and dev split", ""]
    for sp in ("test", "dev"):
        rows = []
        for r in o["rows"]:
            a, b = r["s3"][sp], r["s2"][sp]
            rows.append(
                [
                    r["name"],
                    str(a["n"]),
                    ci(a["acc_fraction"], a["acc_fraction_ci"]),
                    ci(a["acc_binary"], a["acc_binary_ci"]),
                    ci(b["acc_fraction"], b["acc_fraction_ci"]),
                    ci(b["acc_binary"], b["acc_binary_ci"]),
                ]
            )
        L += [
            f"### {sp}",
            "",
            score.md_table(
                ["config", "n", "v3 fraction", "v3 binary", "v2 fraction", "v2 binary"], rows
            ),
            "",
        ]
    L += ["## All 67 questions (R1 and R2), where both releases exist", ""]
    rows = []
    for tag, v in o["all67"].items():
        for split in ("all", "test"):
            a, b = v["s3"][split], v["s2"][split]
            rows.append(
                [
                    f"{tag}, {split}",
                    str(a["n"]),
                    ci(a["acc_fraction"], a["acc_fraction_ci"]),
                    ci(a["acc_binary"], a["acc_binary_ci"]),
                    ci(b["acc_fraction"], b["acc_fraction_ci"]),
                    ci(b["acc_binary"], b["acc_binary_ci"]),
                ]
            )
    L += [score.md_table(["config, split", "n", "v3 fraction", "v3 binary", "v2 fraction",
                          "v2 binary"], rows), "",
          ("The clean reference exists for R2 only (36 questions); no clean R1 run was made, so "
           "the 67-question rows are the earlier full run (fin_full_r2 + fin_full_r1) and the "
           "learn passes."), ""]  # fmt: skip
    L += ["## Per kind (v3 claim fraction / binary, n)", ""]
    rows = []
    for k in o["kinds"]:
        row = [f"{k} (n={o['by_kind_n'][k]} in the reference)"]
        for r in o["rows"]:
            x = r["s3"]["by_kind"].get(k)
            row.append(
                "-" if not x else f"{f2(x['acc_fraction'])} / {f2(x['acc_binary'])} (n={x['n']})"
            )
        rows.append(row)
    L += [score.md_table(["kind", *[r["name"] for r in o["rows"]]], rows), ""]
    L += ["## Calls and tokens per answer", "",
          score.md_table(["config", "run", "n", "calls", "tokens in", "tokens out", "wall s",
                          "comparable"],
                         [[r["name"], r["run"], str(r["cost"]["n"]), f"{r['cost']['calls']:.2f}",
                           f"{r['cost']['tokens_in']:.0f}", f"{r['cost']['tokens_out']:.0f}",
                           f"{r['cost']['wall_s']:.1f}", "yes" if r["comparable"] else "NO"]
                          for r in o["rows"]]), "",
          "Per answer, from out/eval/<run>/answers.jsonl. Comparability from the run log and "
          "the cached_calls column (brain/runnotes.py):", ""]  # fmt: skip
    L += [f"- {n}" for n in o["notes"].values()]
    L += [
        "",
        "Calls and tokens count model calls, cached or not, so they stay meaningful for a "
        "replay; wall time does not.",
        "",
    ]
    # noise floor
    L += ["## Noise floor", "",
          ("Same questions, two runs, scored by the same method. 'Same condition' pairs differ "
           "only in the model samples (fresh draws via the cache salt, or an older run). Flips "
           "are questions whose binary label (fraction >= 0.7) differs. Differences are second "
           "minus first. Any ablation difference smaller than this noise is not distinguishable "
           "from it."), ""]  # fmt: skip
    hdr = [
        "pair (first vs second)",
        "n",
        "flips v3",
        "flip rate v3",
        "mean abs diff v3",
        "mean signed diff v3",
        "flips v2",
        "flip rate v2",
        "mean abs diff v2",
        "mean signed diff v2",
        "answers with identical text (line / line+claims)",
    ]
    for title, grp in (
        ("Same condition, only sampling differs", "noise_same"),
        ("Different db (memory effect, not noise)", "noise_db"),
        ("Sanity: exact replay", "noise_sanity"),
    ):
        rows = []
        for r in o[grp]:
            a, b, t = r["v3"], r["v2"], r["text"]
            rows.append(
                [
                    r["why"],
                    str(a["n"]),
                    str(a["flips"]),
                    f"{a['flip_rate']:.2f}",
                    f"{a['mean_abs_fraction_diff']:.3f}",
                    f"{a['mean_signed_delta']:+.3f} [{a['ci'][0]:+.3f}, {a['ci'][1]:+.3f}]",
                    str(b["flips"]),
                    f"{b['flip_rate']:.2f}",
                    f"{b['mean_abs_fraction_diff']:.3f}",
                    f"{b['mean_signed_delta']:+.3f} [{b['ci'][0]:+.3f}, {b['ci'][1]:+.3f}]",
                    f"{t['line_identical']} / {t['line_and_claims_identical']} of {t['n_common']}",
                ]
            )
        L += [f"### {title}", "", score.md_table(hdr, rows), ""]
    L += [(f"Noise bound used below: the larger half-width of the 95% CI of the signed paired "
           f"difference over the two same-condition pairs, {o['noise_bound']:.3f} for v3 "
           f"({o['noise_bound_v2']:.3f} for v2). A mean delta no larger than this is what two "
           "samples of the same condition can show by themselves. Per-question noise is much "
           "larger (see mean abs diff and flip rate): a single question moving is not evidence "
           "of anything. Seven ablation comparisons are made against one reference with no "
           "multiplicity correction, so about one interval in three can exclude 0 by chance "
           "alone at 95% (7 x 0.05 = 0.35, derived)."), ""]  # fmt: skip
    L += ["## Conclusions (from the numbers above)", ""]
    for r in o["rows"]:
        if "d3" in r and r["label"] != "full-old@R2":
            L.append(verdict(r, o["noise_bound"]))
    r_old = next((r for r in o["rows"] if r["label"] == "full-old@R2"), None)
    if r_old:
        L.append(verdict(r_old, o["noise_bound"]).replace("- ", "- (check, same condition) ", 1))
    L += ["", ("Reading: these are 36 questions per config with a binary label that sits near the "
               "floor under v3, so the binary tests have almost no power; the paired fraction "
               "delta is the more informative column. Replay and resumed rows are flagged in the "
               "cost table; they do not change the scores."), ""]  # fmt: skip
    L += ["## Against the earlier published ablation numbers", "",
          ("Earlier ablations (out/final/judges_v3/results_final.md) compared against the older "
           "reference fin_full_r2 (26 resumed rows plus 10 fresh). Same ablation runs, new "
           "reference:"), ""]  # fmt: skip
    rows = []
    for r in o["rows"]:
        old = o["vs_old_reference"].get(r["label"])
        if not old or "d3" not in r:
            continue
        mo, mn = old["mc3"], r["mc3"]
        rows.append([r["name"], f"{old['d3']['mean']:+.3f} [{old['d3']['ci'][0]:+.3f}, "
                     f"{old['d3']['ci'][1]:+.3f}]", f"{mo['full_only']}/{mo['ablated_only']}, "
                     f"p={mo['p']:.3f}", f"{r['d3']['mean']:+.3f} [{r['d3']['ci'][0]:+.3f}, "
                     f"{r['d3']['ci'][1]:+.3f}]", f"{mn['full_only']}/{mn['ablated_only']}, "
                     f"p={mn['p']:.3f}"])  # fmt: skip
    L += [
        score.md_table(
            [
                "config",
                "delta vs old reference",
                "McNemar old",
                "delta vs clean reference",
                "McNemar clean",
            ],
            rows,
        ),
        "",
    ]
    L += [
        "## Run notes",
        "",
        f"- rescore wall {res['wall_s']} s, new LLM log lines {res['new_llm_calls']}.",
        f"- claims sha256 {res['claims_sha256'][:12]}, one repeat per run, seed 42 for the "
        "bootstrap.",
        "- generated by scripts/final_report.py from the rescore json.",
        "",
    ]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, default=ROOT / "out/final/judges_v3/results_a4.json")
    ap.add_argument("--stem", type=Path, default=ROOT / "out/final/results_final")
    a = ap.parse_args(argv)
    res = json.loads(a.results.read_text(encoding="utf-8"))
    o = build(res)
    a.stem.with_suffix(".json").write_text(json.dumps(o, indent=1), encoding="utf-8")
    a.stem.with_suffix(".md").write_text(render(o, res), encoding="utf-8")
    print(f"wrote {a.stem}.md and .json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
