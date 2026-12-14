# Evaluation results, claim-level scoring v3 (headline) with v2 beside it

Headline method is v3: a literal pre-check (brain/precheck.py) plus the judges that passed calibration at 85% (haiku); qwen and llama were dropped. v2 (haiku and qwen, split counts 0.5) is shown beside it on the same answers. Pointers: out/results.md is the v1 method (whole-answer judge consensus), out/results_claims.md is v2 on the M6 runs. The rescore json behind this file is out/final/judges_v3/results_a4.json (reproduce with `scripts/run_judges_v3.sh a4` then `python scripts/final_report.py`). Earlier v3 runs on the older sets are out/final/judges_v3/results_final.md and results_m6.md.

An answer is correct when its claim fraction is >= 0.7. This is LLM-judged against frozen claims, not ground truth. Absolute levels depend on one judge (haiku) that was checked on a 40-pair synthetic set.

Reference for every delta: full-clean@R2 (run fin2_full_r2, fresh samples, learned db, one invocation). Deltas are paired by question; CI = 95% bootstrap of the paired differences (2000 resamples, seed 42); McNemar is the exact two-sided test on the binary label. Rows with other questions (R1) have no paired delta.

## Judge calibration

| judge | accuracy | yes on 20 positives | yes on 20 negatives | passed |
|---|---|---|---|---|
| haiku | 0.925 (37/40) | 0.85 | 0.00 | yes |
| qwen | 0.550 (22/40) | 0.10 | 0.00 | dropped |
| llama | 0.750 (30/40) | 0.55 | 0.05 | dropped |

Source: out/final/judges_v3/calibration.json, set eval/calibration_claims.yaml.

## Deterministic pre-check coverage

Over all 2318 claim-answer pairs scored in this rescore (every run incl. the m6 runs) the pre-check settled 1119 (156 yes, 963 no); where haiku and qwen agreed (742) it matched them 601 times.

| config | pre-checked | claims | share |
|---|---|---|---|
| full (clean reference) | 71 | 149 | 0.48 |
| full-prelearn (no memory facts) | 69 | 149 | 0.46 |
| no-memory (learned db) | 71 | 149 | 0.48 |
| no-graph | 72 | 149 | 0.48 |
| no-live-with-memory | 71 | 149 | 0.48 |
| no-live-clean (replay of m6) | 72 | 149 | 0.48 |
| no-live-fresh | 72 | 149 | 0.48 |
| learn pass | 71 | 149 | 0.48 |
| full-old (earlier reference, mixed rows) | 72 | 149 | 0.48 |
| full@R1 | 64 | 127 | 0.50 |
| learn pass@R1 | 64 | 127 | 0.50 |

## Accuracy per config, all questions in scope

| config | run | n | v3 claim fraction [95% CI] | v3 binary | delta fraction vs ref [95% CI] | up/down | McNemar: lost/won, p | v2 claim fraction | v2 delta [CI] |
|---|---|---|---|---|---|---|---|---|---|
| full (clean reference) | fin2_full_r2 | 36 | 0.24 [0.16, 0.32] | 0.06 [0.00, 0.14] | n/a | - | n/a | 0.36 [0.26, 0.45] | n/a |
| full-prelearn (no memory facts) | fin2_full_prelearn_r2 | 36 | 0.19 [0.12, 0.27] | 0.03 [0.00, 0.08] | -0.051 [-0.116, +0.009] | 4/9 | 1/0, p=1.000 | 0.32 [0.23, 0.42] | -0.032 [-0.090, +0.022] |
| no-memory (learned db) | fin_nomem_r2 | 36 | 0.17 [0.11, 0.25] | 0.03 [0.00, 0.08] | -0.070 [-0.156, +0.009] | 6/14 | 2/1, p=1.000 | 0.37 [0.29, 0.46] | +0.018 [-0.052, +0.088] |
| no-graph | fin_nograph_r2 | 36 | 0.21 [0.13, 0.30] | 0.08 [0.00, 0.19] | -0.036 [-0.092, +0.018] | 4/9 | 1/2, p=1.000 | 0.36 [0.28, 0.45] | +0.007 [-0.063, +0.074] |
| no-live-with-memory | fin_nolive_r2 | 36 | 0.23 [0.14, 0.32] | 0.08 [0.00, 0.19] | -0.018 [-0.081, +0.054] | 4/9 | 1/2, p=1.000 | 0.36 [0.25, 0.47] | +0.006 [-0.064, +0.073] |
| no-live-clean (replay of m6) | fin2_nolive_clean_r2 | 36 | 0.19 [0.11, 0.27] | 0.03 [0.00, 0.08] | -0.059 [-0.138, +0.018] | 5/12 | 2/1, p=1.000 | 0.33 [0.24, 0.42] | -0.027 [-0.119, +0.059] |
| no-live-fresh | fin2_nolive_fresh_r2 | 36 | 0.17 [0.10, 0.24] | 0.03 [0.00, 0.08] | -0.079 [-0.157, -0.006] | 5/12 | 2/1, p=1.000 | 0.33 [0.24, 0.42] | -0.030 [-0.107, +0.044] |
| learn pass | fin_p1_r2 | 36 | 0.19 [0.13, 0.26] | 0.00 [0.00, 0.00] | -0.053 [-0.130, +0.019] | 5/10 | 2/0, p=0.500 | 0.35 [0.27, 0.43] | -0.003 [-0.083, +0.073] |
| full-old (earlier reference, mixed rows) | fin_full_r2 | 36 | 0.25 [0.17, 0.33] | 0.03 [0.00, 0.08] | +0.001 [-0.067, +0.068] | 8/9 | 1/0, p=1.000 | 0.42 [0.32, 0.50] | +0.059 [-0.009, +0.132] |
| full@R1 | fin_full_r1 | 31 | 0.24 [0.16, 0.33] | 0.03 [0.00, 0.10] | n/a | - | n/a | 0.37 [0.28, 0.47] | n/a |
| learn pass@R1 | fin_p1_r1 | 31 | 0.18 [0.12, 0.25] | 0.03 [0.00, 0.10] | n/a | - | n/a | 0.35 [0.26, 0.44] | n/a |

lost/won in the McNemar column: questions the reference got right and the config wrong / the reverse. up/down: questions where the config's claim fraction is higher / lower than the reference. n/a: different questions (R1) or the reference itself. v2 binary: full (clean reference) 0.17 [0.06, 0.31]; full-prelearn (no memory facts) 0.19 [0.08, 0.33]; no-memory (learned db) 0.17 [0.06, 0.31]; no-graph 0.14 [0.03, 0.25]; no-live-with-memory 0.19 [0.06, 0.33]; no-live-clean (replay of m6) 0.11 [0.03, 0.22]; no-live-fresh 0.14 [0.03, 0.25]; learn pass 0.11 [0.03, 0.22]; full-old (earlier reference, mixed rows) 0.22 [0.08, 0.36]; full@R1 0.16 [0.03, 0.29]; learn pass@R1 0.13 [0.03, 0.26].

## Test split (headline) and dev split

### test

| config | n | v3 fraction | v3 binary | v2 fraction | v2 binary |
|---|---|---|---|---|---|
| full (clean reference) | 16 | 0.28 [0.17, 0.39] | 0.00 [0.00, 0.00] | 0.38 [0.24, 0.53] | 0.19 [0.00, 0.38] |
| full-prelearn (no memory facts) | 16 | 0.24 [0.13, 0.36] | 0.00 [0.00, 0.00] | 0.38 [0.24, 0.53] | 0.31 [0.12, 0.56] |
| no-memory (learned db) | 16 | 0.15 [0.07, 0.25] | 0.00 [0.00, 0.00] | 0.42 [0.31, 0.54] | 0.19 [0.00, 0.38] |
| no-graph | 16 | 0.25 [0.12, 0.41] | 0.06 [0.00, 0.19] | 0.46 [0.34, 0.58] | 0.25 [0.06, 0.44] |
| no-live-with-memory | 16 | 0.30 [0.17, 0.43] | 0.06 [0.00, 0.19] | 0.42 [0.26, 0.57] | 0.25 [0.06, 0.50] |
| no-live-clean (replay of m6) | 16 | 0.24 [0.12, 0.40] | 0.06 [0.00, 0.19] | 0.41 [0.28, 0.54] | 0.19 [0.00, 0.38] |
| no-live-fresh | 16 | 0.20 [0.09, 0.32] | 0.06 [0.00, 0.19] | 0.36 [0.23, 0.50] | 0.12 [0.00, 0.31] |
| learn pass | 16 | 0.21 [0.11, 0.33] | 0.00 [0.00, 0.00] | 0.40 [0.30, 0.49] | 0.12 [0.00, 0.31] |
| full-old (earlier reference, mixed rows) | 16 | 0.27 [0.16, 0.39] | 0.00 [0.00, 0.00] | 0.45 [0.31, 0.59] | 0.31 [0.12, 0.56] |
| full@R1 | 12 | 0.12 [0.04, 0.21] | 0.00 [0.00, 0.00] | 0.26 [0.15, 0.38] | 0.00 [0.00, 0.00] |
| learn pass@R1 | 12 | 0.14 [0.06, 0.23] | 0.00 [0.00, 0.00] | 0.29 [0.14, 0.45] | 0.08 [0.00, 0.25] |

### dev

| config | n | v3 fraction | v3 binary | v2 fraction | v2 binary |
|---|---|---|---|---|---|
| full (clean reference) | 20 | 0.22 [0.11, 0.33] | 0.10 [0.00, 0.25] | 0.34 [0.21, 0.47] | 0.15 [0.00, 0.30] |
| full-prelearn (no memory facts) | 20 | 0.15 [0.07, 0.26] | 0.05 [0.00, 0.15] | 0.28 [0.16, 0.40] | 0.10 [0.00, 0.25] |
| no-memory (learned db) | 20 | 0.19 [0.10, 0.31] | 0.05 [0.00, 0.15] | 0.33 [0.22, 0.45] | 0.15 [0.00, 0.30] |
| no-graph | 20 | 0.18 [0.08, 0.30] | 0.10 [0.00, 0.25] | 0.28 [0.18, 0.39] | 0.05 [0.00, 0.15] |
| no-live-with-memory | 20 | 0.17 [0.06, 0.30] | 0.10 [0.00, 0.25] | 0.32 [0.19, 0.45] | 0.15 [0.00, 0.30] |
| no-live-clean (replay of m6) | 20 | 0.14 [0.05, 0.24] | 0.00 [0.00, 0.00] | 0.26 [0.16, 0.38] | 0.05 [0.00, 0.15] |
| no-live-fresh | 20 | 0.14 [0.06, 0.23] | 0.00 [0.00, 0.00] | 0.30 [0.19, 0.42] | 0.15 [0.00, 0.35] |
| learn pass | 20 | 0.17 [0.09, 0.27] | 0.00 [0.00, 0.00] | 0.32 [0.20, 0.43] | 0.10 [0.00, 0.25] |
| full-old (earlier reference, mixed rows) | 20 | 0.23 [0.13, 0.33] | 0.05 [0.00, 0.15] | 0.39 [0.27, 0.50] | 0.15 [0.00, 0.30] |
| full@R1 | 19 | 0.31 [0.20, 0.43] | 0.05 [0.00, 0.16] | 0.45 [0.33, 0.57] | 0.26 [0.11, 0.47] |
| learn pass@R1 | 19 | 0.20 [0.12, 0.30] | 0.05 [0.00, 0.16] | 0.39 [0.28, 0.50] | 0.16 [0.00, 0.32] |

## All 67 questions (R1 and R2), where both releases exist

| config, split | n | v3 fraction | v3 binary | v2 fraction | v2 binary |
|---|---|---|---|---|---|
| full (earlier reference R2 + R1), all | 67 | 0.24 [0.19, 0.30] | 0.03 [0.00, 0.07] | 0.40 [0.33, 0.46] | 0.19 [0.10, 0.28] |
| full (earlier reference R2 + R1), test | 28 | 0.21 [0.13, 0.30] | 0.00 [0.00, 0.00] | 0.37 [0.27, 0.47] | 0.18 [0.04, 0.32] |
| learn pass R2 + R1, all | 67 | 0.19 [0.14, 0.23] | 0.01 [0.00, 0.04] | 0.35 [0.29, 0.41] | 0.12 [0.04, 0.21] |
| learn pass R2 + R1, test | 28 | 0.18 [0.11, 0.26] | 0.00 [0.00, 0.00] | 0.35 [0.26, 0.44] | 0.11 [0.00, 0.21] |

The clean reference exists for R2 only (36 questions); no clean R1 run was made, so the 67-question rows are the earlier full run (fin_full_r2 + fin_full_r1) and the learn passes.

## Per kind (v3 claim fraction / binary, n)

| kind | full (clean reference) | full-prelearn (no memory facts) | no-memory (learned db) | no-graph | no-live-with-memory | no-live-clean (replay of m6) | no-live-fresh | learn pass | full-old (earlier reference, mixed rows) | full@R1 | learn pass@R1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| adversarial (n=4 in the reference) | 0.46 / 0.00 (n=4) | 0.40 / 0.00 (n=4) | 0.29 / 0.00 (n=4) | 0.41 / 0.00 (n=4) | 0.40 / 0.00 (n=4) | 0.25 / 0.00 (n=4) | 0.38 / 0.25 (n=4) | 0.24 / 0.00 (n=4) | 0.35 / 0.00 (n=4) | 0.43 / 0.20 (n=5) | 0.32 / 0.20 (n=5) |
| behaviour (n=3 in the reference) | 0.28 / 0.00 (n=3) | 0.19 / 0.00 (n=3) | 0.25 / 0.00 (n=3) | 0.44 / 0.33 (n=3) | 0.00 / 0.00 (n=3) | 0.36 / 0.00 (n=3) | 0.11 / 0.00 (n=3) | 0.28 / 0.00 (n=3) | 0.28 / 0.00 (n=3) | 0.25 / 0.00 (n=4) | 0.15 / 0.00 (n=4) |
| change (n=8 in the reference) | 0.19 / 0.00 (n=8) | 0.10 / 0.00 (n=8) | 0.08 / 0.00 (n=8) | 0.16 / 0.12 (n=8) | 0.19 / 0.00 (n=8) | 0.12 / 0.12 (n=8) | 0.07 / 0.00 (n=8) | 0.19 / 0.00 (n=8) | 0.20 / 0.00 (n=8) | - | - |
| conflict (n=3 in the reference) | 0.32 / 0.33 (n=3) | 0.15 / 0.00 (n=3) | 0.23 / 0.00 (n=3) | 0.15 / 0.00 (n=3) | 0.40 / 0.00 (n=3) | 0.33 / 0.00 (n=3) | 0.25 / 0.00 (n=3) | 0.40 / 0.00 (n=3) | 0.23 / 0.00 (n=3) | 0.19 / 0.00 (n=6) | 0.21 / 0.00 (n=6) |
| live (n=10 in the reference) | 0.16 / 0.10 (n=10) | 0.10 / 0.10 (n=10) | 0.09 / 0.00 (n=10) | 0.12 / 0.10 (n=10) | 0.12 / 0.10 (n=10) | 0.04 / 0.00 (n=10) | 0.11 / 0.00 (n=10) | 0.06 / 0.00 (n=10) | 0.17 / 0.10 (n=10) | 0.16 / 0.00 (n=10) | 0.12 / 0.00 (n=10) |
| procedure (n=4 in the reference) | 0.10 / 0.00 (n=4) | 0.10 / 0.00 (n=4) | 0.10 / 0.00 (n=4) | 0.05 / 0.00 (n=4) | 0.00 / 0.00 (n=4) | 0.05 / 0.00 (n=4) | 0.00 / 0.00 (n=4) | 0.10 / 0.00 (n=4) | 0.15 / 0.00 (n=4) | 0.23 / 0.00 (n=3) | 0.07 / 0.00 (n=3) |
| unknown (n=4 in the reference) | 0.42 / 0.00 (n=4) | 0.52 / 0.00 (n=4) | 0.44 / 0.25 (n=4) | 0.35 / 0.00 (n=4) | 0.67 / 0.50 (n=4) | 0.50 / 0.00 (n=4) | 0.44 / 0.00 (n=4) | 0.35 / 0.00 (n=4) | 0.52 / 0.00 (n=4) | 0.22 / 0.00 (n=3) | 0.22 / 0.00 (n=3) |

## Calls and tokens per answer

| config | run | n | calls | tokens in | tokens out | wall s | comparable |
|---|---|---|---|---|---|---|---|
| full (clean reference) | fin2_full_r2 | 36 | 3.64 | 24897 | 1849 | 53.2 | yes |
| full-prelearn (no memory facts) | fin2_full_prelearn_r2 | 36 | 3.78 | 25993 | 2008 | 46.3 | yes |
| no-memory (learned db) | fin_nomem_r2 | 36 | 3.69 | 109115 | 2019 | 34.6 | NO |
| no-graph | fin_nograph_r2 | 36 | 3.83 | 26509 | 1945 | 47.2 | yes |
| no-live-with-memory | fin_nolive_r2 | 36 | 3.75 | 26080 | 1776 | 16.9 | yes |
| no-live-clean (replay of m6) | fin2_nolive_clean_r2 | 36 | 3.81 | 26241 | 1979 | 1.2 | NO |
| no-live-fresh | fin2_nolive_fresh_r2 | 36 | 3.81 | 26349 | 2045 | 28.8 | yes |
| learn pass | fin_p1_r2 | 36 | 3.72 | 206419 | 2167 | 31.1 | NO |
| full-old (earlier reference, mixed rows) | fin_full_r2 | 36 | 3.61 | 108385 | 1937 | 33.2 | NO |
| full@R1 | fin_full_r1 | 31 | 3.61 | 68901 | 1916 | 30.7 | NO |
| learn pass@R1 | fin_p1_r1 | 31 | 3.68 | 98012 | 1904 | 28.1 | NO |

Per answer, from out/eval/<run>/answers.jsonl. Comparability from the run log and the cached_calls column (brain/runnotes.py):

- fin2_full_r2: all 36 rows answered in one invocation, none resumed, 0 fully cached.
- fin2_full_prelearn_r2: all 36 rows answered in one invocation, none resumed, 0 fully cached.
- fin_nomem_r2: 10 of 36 rows had every call served from the cache (their wall time is a cache read); wall and token numbers are not comparable.
- fin_nograph_r2: all 36 rows answered in one invocation, none resumed, 0 fully cached.
- fin_nolive_r2: all 36 rows answered in one invocation, none resumed, 0 fully cached.
- fin2_nolive_clean_r2: replay: 36 of 36 rows had every call served from the cache, so wall and tokens are replay values; wall and token numbers are not comparable.
- fin2_nolive_fresh_r2: all 36 rows answered in one invocation, none resumed, 0 fully cached.
- fin_p1_r2: 12 of 36 rows had every call served from the cache (their wall time is a cache read); wall and token numbers are not comparable.
- fin_full_r2: 26 of 36 rows were resumed from an earlier invocation; wall and token numbers are not comparable.
- fin_full_r1: 1 of 31 rows had every call served from the cache (their wall time is a cache read); 26 of 31 rows were resumed from an earlier invocation; wall and token numbers are not comparable.
- fin_p1_r1: 7 of 31 rows had every call served from the cache (their wall time is a cache read); wall and token numbers are not comparable.

Calls and tokens count model calls, cached or not, so they stay meaningful for a replay; wall time does not.

## Noise floor

Same questions, two runs, scored by the same method. 'Same condition' pairs differ only in the model samples (fresh draws via the cache salt, or an older run). Flips are questions whose binary label (fraction >= 0.7) differs. Differences are second minus first. Any ablation difference smaller than this noise is not distinguishable from it.

### Same condition, only sampling differs

| pair (first vs second) | n | flips v3 | flip rate v3 | mean abs diff v3 | mean signed diff v3 | flips v2 | flip rate v2 | mean abs diff v2 | mean signed diff v2 | answers with identical text (line / line+claims) |
|---|---|---|---|---|---|---|---|---|---|---|
| full, earlier reference vs clean reference | 36 | 1 | 0.03 | 0.134 | -0.001 [-0.068, +0.067] | 6 | 0.17 | 0.156 | -0.059 [-0.132, +0.009] | 0 / 0 of 36 |
| no-live, m6 run vs fresh sample | 36 | 2 | 0.06 | 0.098 | -0.020 [-0.082, +0.040] | 3 | 0.08 | 0.176 | -0.003 [-0.077, +0.069] | 1 / 0 of 36 |

### Different db (memory effect, not noise)

| pair (first vs second) | n | flips v3 | flip rate v3 | mean abs diff v3 | mean signed diff v3 | flips v2 | flip rate v2 | mean abs diff v2 | mean signed diff v2 | answers with identical text (line / line+claims) |
|---|---|---|---|---|---|---|---|---|---|---|
| full, learned db vs db without memory facts (different db, memory effect, not noise) | 36 | 1 | 0.03 | 0.113 | -0.051 [-0.116, +0.009] | 5 | 0.14 | 0.112 | -0.032 [-0.090, +0.022] | 1 / 0 of 36 |

### Sanity: exact replay

| pair (first vs second) | n | flips v3 | flip rate v3 | mean abs diff v3 | mean signed diff v3 | flips v2 | flip rate v2 | mean abs diff v2 | mean signed diff v2 | answers with identical text (line / line+claims) |
|---|---|---|---|---|---|---|---|---|---|---|
| no-live, m6 run vs its exact replay | 36 | 0 | 0.00 | 0.000 | +0.000 [+0.000, +0.000] | 0 | 0.00 | 0.000 | +0.000 [+0.000, +0.000] | 36 / 36 of 36 |

Noise bound used below: the larger half-width of the 95% CI of the signed paired difference over the two same-condition pairs, 0.067 for v3 (0.073 for v2). A mean delta no larger than this is what two samples of the same condition can show by themselves. Per-question noise is much larger (see mean abs diff and flip rate): a single question moving is not evidence of anything. Seven ablation comparisons are made against one reference with no multiplicity correction, so about one interval in three can exclude 0 by chance alone at 95% (7 x 0.05 = 0.35, derived).

## Conclusions (from the numbers above)

- full-prelearn (no memory facts) (fin2_full_prelearn_r2): claim fraction -0.051 [-0.116, +0.009], binary 1 lost / 0 won, McNemar p 1.000; no detectable effect (the interval includes 0) and the delta is within the same-condition noise (0.067).
- no-memory (learned db) (fin_nomem_r2): claim fraction -0.070 [-0.156, +0.009], binary 2 lost / 1 won, McNemar p 1.000; no detectable effect (the interval includes 0).
- no-graph (fin_nograph_r2): claim fraction -0.036 [-0.092, +0.018], binary 1 lost / 2 won, McNemar p 1.000; no detectable effect (the interval includes 0) and the delta is within the same-condition noise (0.067).
- no-live-with-memory (fin_nolive_r2): claim fraction -0.018 [-0.081, +0.054], binary 1 lost / 2 won, McNemar p 1.000; no detectable effect (the interval includes 0) and the delta is within the same-condition noise (0.067).
- no-live-clean (replay of m6) (fin2_nolive_clean_r2): claim fraction -0.059 [-0.138, +0.018], binary 2 lost / 1 won, McNemar p 1.000; no detectable effect (the interval includes 0) and the delta is within the same-condition noise (0.067).
- no-live-fresh (fin2_nolive_fresh_r2): claim fraction -0.079 [-0.157, -0.006], binary 2 lost / 1 won, McNemar p 1.000; the interval excludes 0 and the delta is larger than the same-condition noise (0.067): a detectable difference at this n, but it is one of seven unadjusted comparisons and its interval ends close to 0.
- learn pass (fin_p1_r2): claim fraction -0.053 [-0.130, +0.019], binary 2 lost / 0 won, McNemar p 0.500; no detectable effect (the interval includes 0) and the delta is within the same-condition noise (0.067).
- (check, same condition) full-old (earlier reference, mixed rows) (fin_full_r2): claim fraction +0.001 [-0.067, +0.068], binary 1 lost / 0 won, McNemar p 1.000; no detectable effect (the interval includes 0) and the delta is within the same-condition noise (0.067).

Reading: these are 36 questions per config with a binary label that sits near the floor under v3, so the binary tests have almost no power; the paired fraction delta is the more informative column. Replay and resumed rows are flagged in the cost table; they do not change the scores.

## Against the earlier published ablation numbers

Earlier ablations (out/final/judges_v3/results_final.md) compared against the older reference fin_full_r2 (26 resumed rows plus 10 fresh). Same ablation runs, new reference:

| config | delta vs old reference | McNemar old | delta vs clean reference | McNemar clean |
|---|---|---|---|---|
| no-memory (learned db) | -0.072 [-0.150, -0.007] | 1/1, p=1.000 | -0.070 [-0.156, +0.009] | 2/1, p=1.000 |
| no-graph | -0.037 [-0.115, +0.044] | 0/2, p=0.500 | -0.036 [-0.092, +0.018] | 1/2, p=1.000 |
| no-live-with-memory | -0.019 [-0.088, +0.050] | 0/2, p=0.500 | -0.018 [-0.081, +0.054] | 1/2, p=1.000 |
| learn pass | -0.054 [-0.144, +0.025] | 1/0, p=1.000 | -0.053 [-0.130, +0.019] | 2/0, p=0.500 |

## Run notes

- rescore wall 709.3 s, new LLM log lines 4636.
- claims sha256 9bd0e87c0bb0, one repeat per run, seed 42 for the bootstrap.
- generated by scripts/final_report.py from the rescore json.
