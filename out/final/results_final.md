# Evaluation results, claim-level scoring (v2)

Each answer is checked against the atomic claims in eval/gold_claims.yaml (frozen, sha256 9bd0e87c0bb0). Two judges, haiku and local qwen2.5:7b, each say yes or no per claim, blind: they see the question, one claim and the answer text, never the other judge, the config or the gold answer. Claim consensus: both yes 1, both no 0, split 0.5 (disputed). An answer is correct when its consensus fraction is >= 0.7 (fixed before looking at results). Accuracy is also given as the mean claim fraction. This is LLM consensus, not ground truth. out/results.md is the v1 method and is unchanged.

## Judge agreement, v1 against v2

| method | unit | n pairs | Cohen kappa | raw agreement |
|---|---|---|---|---|
| v1 | answer, correct/partial/wrong | 175 | 0.314 | 0.549 |
| v2 | claim, yes/no | 276 | 0.243 | 0.623 |
| v2 | answer, correct at >= 0.7, per judge | 67 | 0.047 | 0.627 |

v1 numbers are from out/results.md (judge consensus over 175 answers, three labels). Claims judged yes: haiku 49, qwen 137 of 276. Source: out/results_claims.json.

## Accuracy per config

### All questions in scope

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| learn-pass@R2 | 36 | 0.11 [0.03, 0.22] | 0.35 [0.27, 0.43] |
| learn-pass@R1 | 31 | 0.13 [0.03, 0.26] | 0.35 [0.26, 0.44] |
| learn pass R1+R2 | 67 | 0.12 [0.04, 0.21] | 0.35 [0.29, 0.41] |

### Test split

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| learn-pass@R2 | 16 | 0.12 [0.00, 0.31] | 0.40 [0.30, 0.49] |
| learn-pass@R1 | 12 | 0.08 [0.00, 0.25] | 0.29 [0.14, 0.45] |
| learn pass R1+R2 | 28 | 0.11 [0.00, 0.21] | 0.35 [0.26, 0.44] |

### Dev split

| config | n questions | accuracy, binary (95% CI) | mean claim fraction (95% CI) |
|---|---|---|---|
| learn-pass@R2 | 20 | 0.10 [0.00, 0.25] | 0.32 [0.20, 0.43] |
| learn-pass@R1 | 19 | 0.16 [0.00, 0.32] | 0.39 [0.28, 0.50] |
| learn pass R1+R2 | 39 | 0.13 [0.03, 0.23] | 0.35 [0.27, 0.43] |

CI: bootstrap, 2000 resamples of questions, seed 42. The R2 runs cover the R2 and R1->R2 questions, the R1 run the R1 ones; the combined row joins them. With n this small the intervals are wide.

### Per kind (all questions in scope)

| kind | learn-pass@R2 | learn-pass@R1 | learn pass R1+R2 |
|---|---|---|---|
| adversarial | 0.25 / 0.56 (n=4) | 0.40 / 0.54 (n=5) | 0.33 / 0.55 (n=9) |
| behaviour | 0.00 / 0.28 (n=3) | 0.00 / 0.29 (n=4) | 0.00 / 0.29 (n=7) |
| change | 0.00 / 0.25 (n=8) | - | 0.00 / 0.25 (n=8) |
| conflict | 0.00 / 0.48 (n=3) | 0.33 / 0.53 (n=6) | 0.22 / 0.51 (n=9) |
| live | 0.10 / 0.26 (n=10) | 0.00 / 0.11 (n=10) | 0.05 / 0.18 (n=20) |
| procedure | 0.00 / 0.40 (n=4) | 0.00 / 0.28 (n=3) | 0.00 / 0.35 (n=7) |
| unknown | 0.50 / 0.51 (n=4) | 0.00 / 0.61 (n=3) | 0.29 / 0.55 (n=7) |

Cells: binary / mean claim fraction.

## Ablations against learn-pass@R2

| config | n common | both correct | both wrong | full only correct | ablated only correct | binary acc diff vs full | McNemar exact p |
|---|---|---|---|---|---|---|---|

McNemar: exact two-sided binomial on the discordant pairs. n is the number of questions both configs answered and both judges scored. Flips down are questions the ablation lost, flips up questions it won.


Reading:


## Deterministic checks (separate from the judge scores)

| check | learn-pass@R2 | learn-pass@R1 | learn pass R1+R2 |
|---|---|---|---|
| unknown_stated | 0.50 (2/4) | 0.67 (2/3) | 0.57 (4/7) |
| missing_named | 1.00 (4/4) | 0.67 (2/3) | 0.86 (6/7) |
| both_values | 0.88 (7/8) | - | 0.88 (7/8) |
| conflict_flagged | 1.00 (3/3) | 1.00 (6/6) | 1.00 (9/9) |
| release_stated | 0.83 (30/36) | 0.87 (27/31) | 0.85 (57/67) |
| locators_valid | 1.00 (36/36) | 1.00 (31/31) | 1.00 (67/67) |

locators_valid per kind (pass/n):

| kind | learn-pass@R2 | learn-pass@R1 | learn pass R1+R2 |
|---|---|---|---|
| adversarial | 4/4 | 5/5 | 9/9 |
| behaviour | 3/3 | 4/4 | 7/7 |
| change | 8/8 | - | 8/8 |
| conflict | 3/3 | 6/6 | 9/9 |
| live | 10/10 | 10/10 | 20/20 |
| procedure | 4/4 | 3/3 | 7/7 |
| unknown | 4/4 | 3/3 | 7/7 |

Rules are in the docstring of brain/claims.py. They read the answer text only and were not tuned on system answers. unknown_stated, missing_named, both_values and conflict_flagged apply to one kind each; release_stated to every question that names 0.30 or 0.31.

## Calls and tokens per answer

| config | n answered | model calls / question | wall s / question | tokens in / question | run wall s |
|---|---|---|---|---|---|
| learn-pass@R2 | 36 | 3.72 | 31.1 | 206419 | 392.9 |
| learn-pass@R1 | 31 | 3.68 | 28.1 | 98012 | 306.0 |

From out/eval/<run>/answers.jsonl and run.json, as in out/results.md. The full@R2 row carries rows from an earlier pass, so its wall and token numbers are not comparable. Wall times are indicative.

## Run notes

- claims judged per config: {'learn-pass@R2': 149, 'learn-pass@R1': 127, 'learn pass R1+R2': 276}; unjudged (a judge gave no usable verdict): {'learn-pass@R2': 0, 'learn-pass@R1': 0, 'learn pass R1+R2': 0}
- rescoring wall time 2.3 s, new LLM log lines 552 (cached calls also log a line)
- repeats=1 per run, so there is no run-to-run variance estimate.
- generated 2026-12-14 06:43 UTC by `brain rescore`.

## Status of this file

Incomplete. Only the learn-while-answering pass (pass 1) is scored here. Pass 2 (full, no-memory, no-graph, no-live on the learned db) did not finish: a 5-hour usage limit hit at about 11:45 and resets at 13:40. There is no headline, no ablation table and no McNemar test in this file; the ablation section above is empty. See docs/worklog_mon.md, step 3c and 5.
