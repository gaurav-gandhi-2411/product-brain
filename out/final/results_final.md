# Evaluation results, claim-level scoring (v2)

Each answer is checked against the atomic claims in eval/gold_claims.yaml (frozen, sha256 9bd0e87c0bb0). Two judges, haiku and local qwen2.5:7b, each say yes or no per claim, blind: they see the question, one claim and the answer text, never the other judge, the config or the gold answer. Claim consensus: both yes 1, both no 0, split 0.5 (disputed). An answer is correct when its consensus fraction is >= 0.7 (fixed before looking at results). Accuracy is also given as the mean claim fraction. This is LLM consensus, not ground truth. out/results.md is the v1 method and is unchanged.

## Judge agreement, v1 against v2

| method | unit | n pairs | Cohen kappa | raw agreement |
|---|---|---|---|---|
| v1 | answer, correct/partial/wrong | 175 | 0.314 | 0.549 |
| v2 | claim, yes/no | 999 | 0.297 | 0.643 |
| v2 | answer, correct at >= 0.7, per judge | 242 | 0.108 | 0.649 |

v1 numbers are from out/results.md (judge consensus over 175 answers, three labels). Claims judged yes: haiku 202, qwen 513 of 999. Source: out/results_claims.json.

## Accuracy per config

### All questions in scope

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| full@R2 | 36 | 0.22 [0.08, 0.36] | 0.42 [0.32, 0.50] |
| no-memory@R2 | 36 | 0.17 [0.06, 0.31] | 0.37 [0.29, 0.46] |
| no-graph@R2 | 36 | 0.14 [0.03, 0.25] | 0.36 [0.28, 0.45] |
| no-live@R2 | 36 | 0.19 [0.06, 0.33] | 0.36 [0.25, 0.47] |
| full@R1 | 31 | 0.16 [0.03, 0.29] | 0.37 [0.28, 0.47] |
| learn-pass@R2 | 36 | 0.11 [0.03, 0.22] | 0.35 [0.27, 0.43] |
| learn-pass@R1 | 31 | 0.13 [0.03, 0.26] | 0.35 [0.26, 0.44] |
| full R1+R2 | 67 | 0.19 [0.10, 0.28] | 0.40 [0.33, 0.46] |

### Test split

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| full@R2 | 16 | 0.31 [0.12, 0.56] | 0.45 [0.31, 0.59] |
| no-memory@R2 | 16 | 0.19 [0.00, 0.38] | 0.42 [0.31, 0.54] |
| no-graph@R2 | 16 | 0.25 [0.06, 0.44] | 0.46 [0.34, 0.58] |
| no-live@R2 | 16 | 0.25 [0.06, 0.50] | 0.42 [0.26, 0.57] |
| full@R1 | 12 | 0.00 [0.00, 0.00] | 0.26 [0.15, 0.38] |
| learn-pass@R2 | 16 | 0.12 [0.00, 0.31] | 0.40 [0.30, 0.49] |
| learn-pass@R1 | 12 | 0.08 [0.00, 0.25] | 0.29 [0.14, 0.45] |
| full R1+R2 | 28 | 0.18 [0.04, 0.32] | 0.37 [0.27, 0.47] |

### Dev split

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| full@R2 | 20 | 0.15 [0.00, 0.30] | 0.39 [0.27, 0.50] |
| no-memory@R2 | 20 | 0.15 [0.00, 0.30] | 0.33 [0.22, 0.45] |
| no-graph@R2 | 20 | 0.05 [0.00, 0.15] | 0.28 [0.18, 0.39] |
| no-live@R2 | 20 | 0.15 [0.00, 0.30] | 0.32 [0.19, 0.45] |
| full@R1 | 19 | 0.26 [0.11, 0.47] | 0.45 [0.33, 0.57] |
| learn-pass@R2 | 20 | 0.10 [0.00, 0.25] | 0.32 [0.20, 0.43] |
| learn-pass@R1 | 19 | 0.16 [0.00, 0.32] | 0.39 [0.28, 0.50] |
| full R1+R2 | 39 | 0.21 [0.08, 0.33] | 0.42 [0.33, 0.50] |

CI: bootstrap, 2000 resamples of questions, seed 42. The R2 runs cover the R2 and R1->R2 questions, the R1 run the R1 ones; the combined row joins them. With n this small the intervals are wide.

### Per kind (all questions in scope)

| kind | full@R2 | no-memory@R2 | no-graph@R2 | no-live@R2 | full@R1 | learn-pass@R2 | learn-pass@R1 | full R1+R2 |
|---|---|---|---|---|---|---|---|---|
| adversarial | 0.75 / 0.64 (n=4) | 0.50 / 0.61 (n=4) | 0.75 / 0.71 (n=4) | 0.50 / 0.64 (n=4) | 0.40 / 0.63 (n=5) | 0.25 / 0.56 (n=4) | 0.40 / 0.54 (n=5) | 0.56 / 0.64 (n=9) |
| behaviour | 0.33 / 0.47 (n=3) | 0.33 / 0.49 (n=3) | 0.00 / 0.47 (n=3) | 0.00 / 0.29 (n=3) | 0.25 / 0.47 (n=4) | 0.00 / 0.28 (n=3) | 0.00 / 0.29 (n=4) | 0.29 / 0.47 (n=7) |
| change | 0.00 / 0.30 (n=8) | 0.00 / 0.18 (n=8) | 0.00 / 0.28 (n=8) | 0.00 / 0.27 (n=8) | - | 0.00 / 0.25 (n=8) | - | 0.00 / 0.30 (n=8) |
| conflict | 0.33 / 0.52 (n=3) | 0.33 / 0.53 (n=3) | 0.00 / 0.41 (n=3) | 0.67 / 0.73 (n=3) | 0.33 / 0.45 (n=6) | 0.00 / 0.48 (n=3) | 0.33 / 0.53 (n=6) | 0.33 / 0.48 (n=9) |
| live | 0.00 / 0.29 (n=10) | 0.00 / 0.30 (n=10) | 0.00 / 0.20 (n=10) | 0.00 / 0.14 (n=10) | 0.00 / 0.15 (n=10) | 0.10 / 0.26 (n=10) | 0.00 / 0.11 (n=10) | 0.00 / 0.22 (n=20) |
| procedure | 0.00 / 0.30 (n=4) | 0.00 / 0.25 (n=4) | 0.00 / 0.25 (n=4) | 0.00 / 0.12 (n=4) | 0.00 / 0.28 (n=3) | 0.00 / 0.40 (n=4) | 0.00 / 0.28 (n=3) | 0.00 / 0.29 (n=7) |
| unknown | 0.75 / 0.73 (n=4) | 0.50 / 0.65 (n=4) | 0.50 / 0.58 (n=4) | 0.75 / 0.83 (n=4) | 0.00 / 0.50 (n=3) | 0.50 / 0.51 (n=4) | 0.00 / 0.61 (n=3) | 0.43 / 0.63 (n=7) |

Cells: binary / mean claim fraction.

## Ablations against full@R2

| config | n common | both correct | both wrong | full only correct | ablated only correct | binary acc diff vs full | McNemar exact p |
|---|---|---|---|---|---|---|---|
| no-memory@R2 | 36 | 5 | 27 | 3 | 1 | -0.06 | 0.625 |
| no-graph@R2 | 36 | 5 | 28 | 3 | 0 | -0.08 | 0.250 |
| no-live@R2 | 36 | 6 | 27 | 2 | 1 | -0.03 | 1.000 |
| learn-pass@R2 | 36 | 3 | 27 | 5 | 1 | -0.11 | 0.219 |

McNemar: exact two-sided binomial on the discordant pairs. n is the number of questions both configs answered and both judges scored. Flips down are questions the ablation lost, flips up questions it won.

- no-memory@R2: lost q-031, q-033, q-046; won q-027
- no-graph@R2: lost q-006, q-031, q-033; won none
- no-live@R2: lost q-006, q-046; won q-027
- learn-pass@R2: lost q-006, q-031, q-033, q-042, q-046; won q-049

Reading:

- no-memory@R2: 3 lost, 1 won, p = 0.625, no detectable effect at this n.
- no-graph@R2: 3 lost, 0 won, p = 0.250, no detectable effect at this n.
- no-live@R2: 2 lost, 1 won, p = 1.000, no detectable effect at this n.
- learn-pass@R2: 5 lost, 1 won, p = 0.219, no detectable effect at this n.

## Deterministic checks (separate from the judge scores)

| check | full@R2 | no-memory@R2 | no-graph@R2 | no-live@R2 | full@R1 | learn-pass@R2 | learn-pass@R1 | full R1+R2 |
|---|---|---|---|---|---|---|---|---|
| unknown_stated | 0.50 (2/4) | 0.50 (2/4) | 0.75 (3/4) | 0.75 (3/4) | 0.33 (1/3) | 0.50 (2/4) | 0.67 (2/3) | 0.43 (3/7) |
| missing_named | 0.50 (2/4) | 0.75 (3/4) | 0.75 (3/4) | 0.75 (3/4) | 0.67 (2/3) | 1.00 (4/4) | 0.67 (2/3) | 0.57 (4/7) |
| both_values | 0.75 (6/8) | 0.62 (5/8) | 0.50 (4/8) | 0.50 (4/8) | - | 0.88 (7/8) | - | 0.75 (6/8) |
| conflict_flagged | 1.00 (3/3) | 1.00 (3/3) | 0.67 (2/3) | 1.00 (3/3) | 0.83 (5/6) | 1.00 (3/3) | 1.00 (6/6) | 0.89 (8/9) |
| release_stated | 0.86 (31/36) | 0.81 (29/36) | 0.78 (28/36) | 0.83 (30/36) | 0.87 (27/31) | 0.83 (30/36) | 0.87 (27/31) | 0.87 (58/67) |
| locators_valid | 1.00 (36/36) | 1.00 (36/36) | 1.00 (36/36) | 1.00 (36/36) | 1.00 (31/31) | 1.00 (36/36) | 1.00 (31/31) | 1.00 (67/67) |

locators_valid per kind (pass/n):

| kind | full@R2 | no-memory@R2 | no-graph@R2 | no-live@R2 | full@R1 | learn-pass@R2 | learn-pass@R1 | full R1+R2 |
|---|---|---|---|---|---|---|---|---|
| adversarial | 4/4 | 4/4 | 4/4 | 4/4 | 5/5 | 4/4 | 5/5 | 9/9 |
| behaviour | 3/3 | 3/3 | 3/3 | 3/3 | 4/4 | 3/3 | 4/4 | 7/7 |
| change | 8/8 | 8/8 | 8/8 | 8/8 | - | 8/8 | - | 8/8 |
| conflict | 3/3 | 3/3 | 3/3 | 3/3 | 6/6 | 3/3 | 6/6 | 9/9 |
| live | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 20/20 |
| procedure | 4/4 | 4/4 | 4/4 | 4/4 | 3/3 | 4/4 | 3/3 | 7/7 |
| unknown | 4/4 | 4/4 | 4/4 | 4/4 | 3/3 | 4/4 | 3/3 | 7/7 |

Rules are in the docstring of brain/claims.py. They read the answer text only and were not tuned on system answers. unknown_stated, missing_named, both_values and conflict_flagged apply to one kind each; release_stated to every question that names 0.30 or 0.31.

## Calls and tokens per answer

| config | n answered | model calls / question | wall s / question | tokens in / question | run wall s |
|---|---|---|---|---|---|
| full@R2 | 36 | 3.61 | 33.2 | 108385 | 172.0 |
| no-memory@R2 | 36 | 3.69 | 34.6 | 109115 | 433.7 |
| no-graph@R2 | 36 | 3.83 | 47.2 | 26509 | 583.2 |
| no-live@R2 | 36 | 3.75 | 16.9 | 26080 | 209.9 |
| full@R1 | 31 | 3.61 | 30.7 | 68901 | 95.3 |
| learn-pass@R2 | 36 | 3.72 | 31.1 | 206419 | 392.9 |
| learn-pass@R1 | 31 | 3.68 | 28.1 | 98012 | 306.0 |

From out/eval/<run>/answers.jsonl and run.json, as in out/results.md. The full@R2 row carries rows from an earlier pass, so its wall and token numbers are not comparable. Wall times are indicative.

## Run notes

- claims judged per config: {'full@R2': 149, 'no-memory@R2': 149, 'no-graph@R2': 149, 'no-live@R2': 149, 'full@R1': 127, 'learn-pass@R2': 149, 'learn-pass@R1': 127, 'full R1+R2': 276}; unjudged (a judge gave no usable verdict): {'full@R2': 0, 'no-memory@R2': 0, 'no-graph@R2': 0, 'no-live@R2': 0, 'full@R1': 0, 'learn-pass@R2': 0, 'learn-pass@R1': 0, 'full R1+R2': 0}
- rescoring wall time 1721.4 s, new LLM log lines 1998 (cached calls also log a line)
- repeats=1 per run, so there is no run-to-run variance estimate.
- generated 2026-12-14 08:59 UTC by `brain rescore`.
