# Evaluation results, claim-level scoring (v2)

Each answer is checked against the atomic claims in eval/gold_claims.yaml (frozen, sha256 9bd0e87c0bb0). Two judges, haiku and local qwen2.5:7b, each say yes or no per claim, blind: they see the question, one claim and the answer text, never the other judge, the config or the gold answer. Claim consensus: both yes 1, both no 0, split 0.5 (disputed). An answer is correct when its consensus fraction is >= 0.7 (fixed before looking at results). Accuracy is also given as the mean claim fraction. This is LLM consensus, not ground truth. out/results.md is the v1 method and is unchanged.

## Judge agreement, v1 against v2

| method | unit | n pairs | Cohen kappa | raw agreement |
|---|---|---|---|---|
| v1 | answer, correct/partial/wrong | 175 | 0.314 | 0.549 |
| v2 | claim, yes/no | 723 | 0.252 | 0.627 |
| v2 | answer, correct at >= 0.7, per judge | 175 | 0.161 | 0.691 |

v1 numbers are from out/results.md (judge consensus over 175 answers, three labels). Claims judged yes: haiku 133, qwen 361 of 723. Source: out/results_claims.json.

## Accuracy per config

### All questions in scope

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| full@R2 | 36 | 0.14 [0.03, 0.25] | 0.37 [0.28, 0.46] |
| no-graph@R2 | 36 | 0.08 [0.00, 0.17] | 0.34 [0.26, 0.41] |
| no-live@R2 | 36 | 0.11 [0.03, 0.22] | 0.33 [0.24, 0.42] |
| no-memory@R2 | 36 | 0.14 [0.03, 0.25] | 0.37 [0.28, 0.46] |
| full@R1 | 31 | 0.03 [0.00, 0.10] | 0.34 [0.26, 0.43] |
| full R1+R2 | 67 | 0.09 [0.03, 0.16] | 0.36 [0.30, 0.42] |

### Test split

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| full@R2 | 16 | 0.19 [0.00, 0.38] | 0.38 [0.24, 0.52] |
| no-graph@R2 | 16 | 0.06 [0.00, 0.19] | 0.34 [0.26, 0.44] |
| no-live@R2 | 16 | 0.19 [0.00, 0.38] | 0.41 [0.28, 0.54] |
| no-memory@R2 | 16 | 0.19 [0.00, 0.38] | 0.38 [0.26, 0.51] |
| full@R1 | 12 | 0.00 [0.00, 0.00] | 0.29 [0.17, 0.41] |
| full R1+R2 | 28 | 0.11 [0.00, 0.25] | 0.34 [0.24, 0.44] |

### Dev split

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| full@R2 | 20 | 0.10 [0.00, 0.25] | 0.36 [0.24, 0.48] |
| no-graph@R2 | 20 | 0.10 [0.00, 0.25] | 0.33 [0.21, 0.44] |
| no-live@R2 | 20 | 0.05 [0.00, 0.15] | 0.26 [0.16, 0.38] |
| no-memory@R2 | 20 | 0.10 [0.00, 0.25] | 0.36 [0.24, 0.48] |
| full@R1 | 19 | 0.05 [0.00, 0.16] | 0.38 [0.27, 0.48] |
| full R1+R2 | 39 | 0.08 [0.00, 0.15] | 0.37 [0.29, 0.45] |

CI: bootstrap, 2000 resamples of questions, seed 42. The R2 runs cover the R2 and R1->R2 questions, the R1 run the R1 ones; the combined row joins them. With n this small the intervals are wide.

### Per kind (all questions in scope)

| kind | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| adversarial | 0.50 / 0.46 (n=4) | 0.25 / 0.46 (n=4) | 0.25 / 0.60 (n=4) | 0.50 / 0.46 (n=4) | 0.20 / 0.63 (n=5) | 0.33 / 0.55 (n=9) |
| behaviour | 0.00 / 0.17 (n=3) | 0.00 / 0.38 (n=3) | 0.00 / 0.40 (n=3) | 0.00 / 0.31 (n=3) | 0.00 / 0.32 (n=4) | 0.00 / 0.26 (n=7) |
| change | 0.00 / 0.23 (n=8) | 0.00 / 0.26 (n=8) | 0.00 / 0.19 (n=8) | 0.00 / 0.21 (n=8) | - | 0.00 / 0.23 (n=8) |
| conflict | 0.00 / 0.58 (n=3) | 0.33 / 0.49 (n=3) | 0.33 / 0.49 (n=3) | 0.00 / 0.54 (n=3) | 0.00 / 0.40 (n=6) | 0.00 / 0.46 (n=9) |
| live | 0.10 / 0.29 (n=10) | 0.00 / 0.23 (n=10) | 0.00 / 0.14 (n=10) | 0.10 / 0.27 (n=10) | 0.00 / 0.14 (n=10) | 0.05 / 0.22 (n=20) |
| procedure | 0.00 / 0.40 (n=4) | 0.00 / 0.28 (n=4) | 0.00 / 0.20 (n=4) | 0.00 / 0.40 (n=4) | 0.00 / 0.28 (n=3) | 0.00 / 0.35 (n=7) |
| unknown | 0.50 / 0.72 (n=4) | 0.25 / 0.54 (n=4) | 0.50 / 0.75 (n=4) | 0.50 / 0.72 (n=4) | 0.00 / 0.50 (n=3) | 0.29 / 0.62 (n=7) |

Cells: binary / mean claim fraction.

## Ablations against full@R2

| config | n common | both correct | both wrong | full only correct | ablated only correct | binary acc diff vs full | McNemar exact p |
|---|---|---|---|---|---|---|---|
| no-graph@R2 | 36 | 2 | 30 | 3 | 1 | -0.06 | 0.625 |
| no-live@R2 | 36 | 3 | 30 | 2 | 1 | -0.03 | 1.000 |
| no-memory@R2 | 36 | 5 | 31 | 0 | 0 | +0.00 | 1.000 |

McNemar: exact two-sided binomial on the discordant pairs. n is the number of questions both configs answered and both judges scored. Flips down are questions the ablation lost, flips up questions it won.

- no-graph@R2: lost q-035, q-042, q-049; won q-031
- no-live@R2: lost q-042, q-049; won q-025
- no-memory@R2: lost none; won none

Reading:

- no-graph@R2: 3 lost, 1 won, p = 0.625, no detectable effect at this n.
- no-live@R2: 2 lost, 1 won, p = 1.000, no detectable effect at this n.
- no-memory@R2: 0 lost, 0 won, p = 1.000, no detectable effect at this n.

## Deterministic checks (separate from the judge scores)

| check | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| unknown_stated | 0.75 (3/4) | 0.50 (2/4) | 0.75 (3/4) | 0.75 (3/4) | 0.67 (2/3) | 0.71 (5/7) |
| missing_named | 1.00 (4/4) | 0.75 (3/4) | 1.00 (4/4) | 1.00 (4/4) | 1.00 (3/3) | 1.00 (7/7) |
| both_values | 0.75 (6/8) | 0.50 (4/8) | 0.50 (4/8) | 0.75 (6/8) | - | 0.75 (6/8) |
| conflict_flagged | 1.00 (3/3) | 0.67 (2/3) | 0.67 (2/3) | 1.00 (3/3) | 0.83 (5/6) | 0.89 (8/9) |
| release_stated | 0.92 (33/36) | 0.75 (27/36) | 0.94 (34/36) | 0.86 (31/36) | 0.90 (28/31) | 0.91 (61/67) |
| locators_valid | 1.00 (36/36) | 1.00 (36/36) | 1.00 (36/36) | 1.00 (36/36) | 1.00 (31/31) | 1.00 (67/67) |

locators_valid per kind (pass/n):

| kind | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| adversarial | 4/4 | 4/4 | 4/4 | 4/4 | 5/5 | 9/9 |
| behaviour | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 7/7 |
| change | 8/8 | 8/8 | 8/8 | 8/8 | - | 8/8 |
| conflict | 3/3 | 3/3 | 3/3 | 3/3 | 6/6 | 9/9 |
| live | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 20/20 |
| procedure | 4/4 | 4/4 | 4/4 | 4/4 | 3/3 | 7/7 |
| unknown | 4/4 | 4/4 | 4/4 | 4/4 | 3/3 | 7/7 |

Rules are in the docstring of brain/claims.py. They read the answer text only and were not tuned on system answers. unknown_stated, missing_named, both_values and conflict_flagged apply to one kind each; release_stated to every question that names 0.30 or 0.31.

## Calls and tokens per answer

| config | n answered | model calls / question | wall s / question | tokens in / question | run wall s |
|---|---|---|---|---|---|
| full@R2 | 36 | 3.78 | 52.1 | 294145 | 0.0 |
| no-graph@R2 | 36 | 3.83 | 57.6 | 26085 | 262.7 |
| no-live@R2 | 36 | 3.81 | 24.3 | 26241 | 295.6 |
| no-memory@R2 | 36 | 3.75 | 22.1 | 272110 | 268.8 |
| full@R1 | 31 | 3.71 | 29.7 | 167460 | 335.5 |

From out/eval/<run>/answers.jsonl and run.json, as in out/results.md. The full@R2 row carries rows from an earlier pass, so its wall and token numbers are not comparable. Wall times are indicative.

## Run notes

- claims judged per config: {'full@R2': 149, 'no-graph@R2': 149, 'no-live@R2': 149, 'no-memory@R2': 149, 'full@R1': 127, 'full R1+R2': 276}; unjudged (a judge gave no usable verdict): {'full@R2': 0, 'no-graph@R2': 0, 'no-live@R2': 0, 'no-memory@R2': 0, 'full@R1': 0, 'full R1+R2': 0}
- rescoring wall time 1685.8 s, new LLM log lines 1446 (cached calls also log a line)
- repeats=1 per run, so there is no run-to-run variance estimate.
- generated 2026-12-14 04:38 UTC by `brain rescore`.

## Notes on these numbers (written after the run)

- The two judges do not agree on how strict to be. haiku marked 133 of 723 claims present (18%), qwen 361 (50%). Claim-level kappa is 0.252 with raw agreement 0.627, answer-level kappa 0.161. v1 had kappa 0.314 and raw agreement 0.549 on a three-label scale, so the labels differ and the raw numbers are not comparable, but kappa did not improve. Splitting the gold answer into claims did not make the judges agree more.
- Because haiku is strict, a consensus fraction of 0.7 is rarely reached: binary accuracy is 0.14 for full@R2 and 0.03 for full@R1, close to the floor. The threshold was fixed in advance and I did not change it. The mean claim fraction (0.33 to 0.37) is the less floor-bound number, and its intervals overlap across all configs.
- No ablation shows a detectable effect. McNemar p is 0.625, 1.000 and 1.000 on at most four discordant questions, so the test cannot see a difference of this size at n=36. The no-memory and full@R2 runs have the same binary result on every question although 13 of the 36 rendered answers differ in text.
- The deterministic checks are a separate, cruder signal: locators_valid is 100% everywhere, conflict_flagged and missing_named are high, both_values is 6/8 for full and 4/8 for no-graph and no-live (n=8, no test run).
- Each judge ran once per claim with no repeats, so there is no estimate of judge noise on the same input.
