# Evaluation results, LLM-consensus grading

Grades are LLM consensus of two blind judges, not ground truth. Consensus rule: both judges map to the same label (correct, partial, wrong; abstained_correctly counts as correct, abstained_wrongly as wrong) -> that label; otherwise the answer is marked disputed and gets half credit. Accuracy is the mean credit (correct 1, partial 0.5, wrong 0, disputed 0.5). This is LLM consensus, not ground truth.

## Headline

### Test split (28 questions)

| measure | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| questions in scope | 16 | 16 | 16 | 16 | 12 | 28 |
| n answered | 16 | 16 | 16 | 16 | 12 | 28 |
| errored | 0 | 0 | 0 | 0 | 0 | 0 |
| accuracy, judge consensus | 0.56 (n=16) | 0.56 (n=16) | 0.56 (n=16) | 0.56 (n=16) | 0.46 (n=12) | 0.52 (n=28) |
| correct/partial/wrong/disputed | 4/6/2/4 | 3/4/1/8 | 4/4/2/6 | 3/6/1/6 | 1/1/2/8 | 5/7/4/12 |
| behaviour_exact (deterministic) | 0.50 | 0.62 | 0.31 | 0.44 | 0.42 | 0.46 |
| behaviour_loose (deterministic) | 0.94 | 0.81 | 0.81 | 0.94 | 0.58 | 0.79 |

Source: measured; answers out/eval/<run>/answers.jsonl, judgments out/judge_log.jsonl; deterministic columns from out/eval/<run>/det_scores.json. The ablation and R2 runs cover the 36 R2-scoped questions only, so their test counts are smaller; 'full R1+R2' joins the R1 run (R1 questions) with the R2 run.

### All 67 questions

| measure | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| questions in scope | 36 | 36 | 36 | 36 | 31 | 67 |
| n answered | 36 | 36 | 36 | 36 | 31 | 67 |
| errored | 0 | 0 | 0 | 0 | 0 | 0 |
| accuracy, judge consensus | 0.51 (n=36) | 0.53 (n=36) | 0.50 (n=36) | 0.50 (n=36) | 0.45 (n=31) | 0.48 (n=67) |
| correct/partial/wrong/disputed | 5/12/4/15 | 6/11/4/15 | 7/9/7/13 | 5/10/5/16 | 1/6/4/20 | 6/18/8/35 |
| behaviour_exact (deterministic) | 0.50 | 0.61 | 0.31 | 0.44 | 0.48 | 0.49 |
| behaviour_loose (deterministic) | 0.86 | 0.81 | 0.67 | 0.86 | 0.68 | 0.78 |

Source: measured; answers out/eval/<run>/answers.jsonl, judgments out/judge_log.jsonl.

## Per kind (all questions)

| kind | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| adversarial | 0.62 / beh 0.25 (n=4) | 0.62 / beh 1.00 (n=4) | 0.75 / beh 0.50 (n=4) | 0.62 / beh 0.25 (n=4) | 0.50 / beh 0.40 (n=5) | 0.56 / beh 0.33 (n=9) |
| behaviour | 0.33 / beh 0.33 (n=3) | 0.50 / beh 0.00 (n=3) | 0.67 / beh 0.00 (n=3) | 0.33 / beh 0.33 (n=3) | 0.50 / beh 0.50 (n=4) | 0.43 / beh 0.43 (n=7) |
| change | 0.44 / beh 0.50 (n=8) | 0.44 / beh 0.88 (n=8) | 0.44 / beh 0.25 (n=8) | 0.44 / beh 0.50 (n=8) | - / beh - (n=0) | 0.44 / beh 0.50 (n=8) |
| conflict | 0.33 / beh 0.33 (n=3) | 0.50 / beh 0.33 (n=3) | 0.17 / beh 0.33 (n=3) | 0.50 / beh 0.33 (n=3) | 0.42 / beh 0.50 (n=6) | 0.39 / beh 0.44 (n=9) |
| live | 0.50 / beh 0.60 (n=10) | 0.45 / beh 0.40 (n=10) | 0.40 / beh 0.20 (n=10) | 0.40 / beh 0.40 (n=10) | 0.40 / beh 0.40 (n=10) | 0.45 / beh 0.50 (n=20) |
| procedure | 0.50 / beh 0.50 (n=4) | 0.50 / beh 1.00 (n=4) | 0.50 / beh 0.50 (n=4) | 0.50 / beh 0.50 (n=4) | 0.50 / beh 0.67 (n=3) | 0.50 / beh 0.57 (n=7) |
| unknown | 0.88 / beh 0.75 (n=4) | 0.88 / beh 0.50 (n=4) | 0.75 / beh 0.50 (n=4) | 0.88 / beh 0.75 (n=4) | 0.50 / beh 0.67 (n=3) | 0.71 / beh 0.71 (n=7) |

Cells: consensus accuracy / deterministic behaviour_exact (n judged). Source: measured; answers out/eval/<run>/answers.jsonl, judgments out/judge_log.jsonl.

## Deterministic checks

All questions:

| deterministic metric | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| ids_exist | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| release_ok | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| stale_free | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| behaviour_exact | 0.50 | 0.61 | 0.31 | 0.44 | 0.48 | 0.49 |
| behaviour_loose | 0.86 | 0.81 | 0.67 | 0.86 | 0.68 | 0.78 |
| recall_cited | 0.33 | 0.36 | 0.29 | 0.34 | 0.31 | 0.32 |

Test split:

| deterministic metric | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| ids_exist | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| release_ok | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| stale_free | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| behaviour_exact | 0.50 | 0.62 | 0.31 | 0.44 | 0.42 | 0.46 |
| behaviour_loose | 0.94 | 0.81 | 0.81 | 0.94 | 0.58 | 0.79 |
| recall_cited | 0.40 | 0.49 | 0.36 | 0.42 | 0.33 | 0.38 |

recall_cited averages over questions with resolvable gold locators only. Source: measured; out/eval/<run>/det_scores.json (brain.score_det).

## Live questions by leak class

| live questions by leak class | full@R2 | no-graph@R2 | no-live@R2 | no-memory@R2 | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| reader A (answerable from stored rows) | 0.56 (n=8) | 0.50 (n=8) | 0.44 (n=8) | 0.44 (n=8) | 0.50 (n=3) | 0.55 (n=11) |
| reader P or N (partial or not in the brain) | 0.25 (n=2) | 0.25 (n=2) | 0.25 (n=2) | 0.25 (n=2) | 0.36 (n=7) | 0.33 (n=9) |

Class from eval/leak_check.yaml reader verdict: A against P and N together. Source: measured; answers out/eval/<run>/answers.jsonl, judgments out/judge_log.jsonl.

## What broke per ablation

### no-graph@R2 vs full@R2
correct -> wrong (0):
- none
wrong -> correct (0):
- none
other changes involving partial or disputed (18): q-006 (wrong -> partial), q-011 (disputed -> partial), q-012 (disputed -> partial), q-014 (disputed -> partial), q-017 (disputed -> wrong), q-019 (partial -> disputed), q-021 (wrong -> disputed), q-031 (disputed -> correct), q-035 (correct -> partial), q-038 (disputed -> correct), q-043 (partial -> disputed), q-046 (partial -> disputed), q-049 (disputed -> partial), q-051 (partial -> disputed), q-053 (partial -> disputed), q-055 (partial -> disputed), q-058 (partial -> disputed), q-059 (disputed -> wrong)
common questions: 36, changed: 18

### no-live@R2 vs full@R2
correct -> wrong (0):
- none
wrong -> correct (1):
- q-006: full answer/answer_with_conflict, ablated answer/answer_with_conflict; routes used only by full: none; retrievals 8 vs 8
other changes involving partial or disputed (20): q-003 (partial -> disputed), q-011 (disputed -> correct), q-012 (disputed -> wrong), q-014 (disputed -> partial), q-016 (disputed -> partial), q-019 (partial -> correct), q-020 (partial -> disputed), q-022 (disputed -> wrong), q-023 (partial -> disputed), q-027 (disputed -> wrong), q-035 (correct -> disputed), q-038 (disputed -> partial), q-042 (disputed -> partial), q-043 (partial -> correct), q-046 (partial -> disputed), q-049 (disputed -> partial), q-051 (partial -> disputed), q-056 (partial -> disputed), q-059 (disputed -> wrong), q-062 (correct -> disputed)
common questions: 36, changed: 21

### no-memory@R2 vs full@R2
correct -> wrong (0):
- none
wrong -> correct (0):
- none
other changes involving partial or disputed (9): q-004 (disputed -> partial), q-025 (wrong -> disputed), q-027 (disputed -> wrong), q-031 (disputed -> correct), q-051 (partial -> disputed), q-053 (partial -> disputed), q-058 (partial -> disputed), q-059 (disputed -> wrong), q-062 (correct -> disputed)
common questions: 36, changed: 9

Flips use consensus labels on questions both runs answered and both judges graded. Causes come from out/traces/<run>/<qid>.jsonl.

## Calls and wall time

| config | n answered | model calls / question | wall s / question | tokens in / question | run wall s |
|---|---|---|---|---|---|
| full@R2 | 36 | 3.78 | 52.1 | 294145 | 0.0 |
| no-graph@R2 | 36 | 3.83 | 57.6 | 26085 | 262.7 |
| no-live@R2 | 36 | 3.81 | 24.3 | 26241 | 295.6 |
| no-memory@R2 | 36 | 3.75 | 22.1 | 272110 | 268.8 |
| full@R1 | 31 | 3.71 | 29.7 | 167460 | 335.5 |

Note: run wall 0.0 s and the token count for full@R2 reflect rows carried over from a pass made before the llm.py token fix, so calls, wall and tokens for that row are not comparable with the other configs; accuracy columns are unaffected.

Source: measured; out/eval/<run>/answers.jsonl and run.json. The answering runs share a machine with other jobs, so wall times are indicative.

## Judges

Judges: haiku (claude cli) and local qwen2.5:7b (temperature 0, seed 42). Each sees the question, the gold answer text, the expected behaviour and the final answer text only; no run name, citations or trace; judging order across configs is shuffled by qid hash.

- Cohen's kappa (correct/partial/wrong): 0.314 over 175 answers both judged; raw agreement 0.549. Unjudged (a judge gave no usable verdict): 0 of 175.
- haiku verdicts: {'partial': 96, 'wrong': 34, 'abstained_correctly': 9, 'correct': 18, 'abstained_wrongly': 18}
- qwen verdicts: {'partial': 73, 'wrong': 27, 'correct': 72, 'abstained_correctly': 2, 'abstained_wrongly': 1}
- Source: measured; out/judge_log.jsonl.

### Calibration (eval/calibration.yaml, 5 items)

| item | stored label | haiku | qwen |
|---|---|---|---|
| q-001 | correct | correct (agree) | correct (agree) |
| q-016 | incorrect | wrong (agree) | wrong (agree) |
| q-032 | correct | correct (agree) | correct (agree) |
| q-042 | incorrect | wrong (agree) | wrong (agree) |
| q-063 | correct | correct (agree) | correct (agree) |

- haiku: agrees with 5/5 stored labels.
- qwen: agrees with 5/5 stored labels.
Agreement rule: a partial or wrong verdict counts as 'incorrect', correct as 'correct'.

## Run metadata

| config | run | status | code_sha | repeats | release |
|---|---|---|---|---|---|
| full@R2 | m6_r2_full | ok | 9850fbc | 1 | R2 |
| no-graph@R2 | m6_r2_nograph | ok | 9850fbc | 1 | R2 |
| no-live@R2 | m6_r2_nolive | ok | 9850fbc | 1 | R2 |
| no-memory@R2 | m6_r2_nomemory | ok | daa54fc | 1 | R2 |
| full@R1 | m6_r1_full | ok | 9b73ad5 | 1 | R1 |

repeats=1 for every run, so the numbers carry no run-to-run variance estimate and differences of one or two questions are within noise. The test split was launched once, errored mid-run on the usage limit, and was rerun with no agent changes in between. Dev and test questions were all run in these runs (split all). The code_sha differs between runs because it records the repo HEAD at launch; git diff 653024b..HEAD over agent, retrieve, pack, render, evalrun, score_det and llm is empty, so the answering code was identical. The full@R2 row shows run wall 0.0 s and about 10x the tokens of the other configs, which suggests its rows were carried over from an earlier pass; its per-question calls, wall and tokens are not comparable with the others (inference, not verified).

Generated 2026-12-13 20:39 UTC by `brain score`.
