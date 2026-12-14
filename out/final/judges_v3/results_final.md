# Claim-level scoring, method v3 (calibrated three-judge vote plus literal pre-check)

Claims file sha256 9bd0e87c0bb0, calibration file sha256 c069c206b9e3. Judges that passed calibration (accuracy >= 0.85): haiku. Rules are in the docstrings of brain/claims_v3.py and brain/precheck.py. The v2 columns are the old method (haiku and qwen, split counts 0.5) on the same answers.

## Calibration

| judge | accuracy | yes on positives | yes on negatives | unanswered | passed |
|---|---|---|---|---|---|
| haiku | 0.925 (37/40) | 0.85 | 0.00 | 0 | yes |
| qwen | 0.550 (22/40) | 0.10 | 0.00 | 0 | DROPPED |
| llama | 0.750 (30/40) | 0.55 | 0.05 | 0 | DROPPED |

## All questions in scope

| config | n | v3 binary | v3 claim fraction | v2 binary | v2 claim fraction |
|---|---|---|---|---|---|
| full@R2 | 36 | 0.03 [0.00, 0.08] | 0.25 [0.17, 0.33] | 0.22 [0.08, 0.36] | 0.42 [0.32, 0.50] |
| no-memory@R2 | 36 | 0.03 [0.00, 0.08] | 0.17 [0.11, 0.25] | 0.17 [0.06, 0.31] | 0.37 [0.29, 0.46] |
| no-graph@R2 | 36 | 0.08 [0.00, 0.19] | 0.21 [0.13, 0.30] | 0.14 [0.03, 0.25] | 0.36 [0.28, 0.45] |
| no-live@R2 | 36 | 0.08 [0.00, 0.19] | 0.23 [0.14, 0.32] | 0.19 [0.06, 0.33] | 0.36 [0.25, 0.47] |
| full@R1 | 31 | 0.03 [0.00, 0.10] | 0.24 [0.16, 0.33] | 0.16 [0.03, 0.29] | 0.37 [0.28, 0.47] |
| learn-pass@R2 | 36 | 0.00 [0.00, 0.00] | 0.19 [0.13, 0.26] | 0.11 [0.03, 0.22] | 0.35 [0.27, 0.43] |
| learn-pass@R1 | 31 | 0.03 [0.00, 0.10] | 0.18 [0.12, 0.25] | 0.13 [0.03, 0.26] | 0.35 [0.26, 0.44] |
| full R1+R2 | 67 | 0.03 [0.00, 0.07] | 0.24 [0.19, 0.30] | 0.19 [0.10, 0.28] | 0.40 [0.33, 0.46] |

## Test split

| config | n | v3 binary | v3 claim fraction | v2 binary | v2 claim fraction |
|---|---|---|---|---|---|
| full@R2 | 16 | 0.00 [0.00, 0.00] | 0.27 [0.16, 0.39] | 0.31 [0.12, 0.56] | 0.45 [0.31, 0.59] |
| no-memory@R2 | 16 | 0.00 [0.00, 0.00] | 0.15 [0.07, 0.25] | 0.19 [0.00, 0.38] | 0.42 [0.31, 0.54] |
| no-graph@R2 | 16 | 0.06 [0.00, 0.19] | 0.25 [0.12, 0.41] | 0.25 [0.06, 0.44] | 0.46 [0.34, 0.58] |
| no-live@R2 | 16 | 0.06 [0.00, 0.19] | 0.30 [0.17, 0.43] | 0.25 [0.06, 0.50] | 0.42 [0.26, 0.57] |
| full@R1 | 12 | 0.00 [0.00, 0.00] | 0.12 [0.04, 0.21] | 0.00 [0.00, 0.00] | 0.26 [0.15, 0.38] |
| learn-pass@R2 | 16 | 0.00 [0.00, 0.00] | 0.21 [0.11, 0.33] | 0.12 [0.00, 0.31] | 0.40 [0.30, 0.49] |
| learn-pass@R1 | 12 | 0.00 [0.00, 0.00] | 0.14 [0.06, 0.23] | 0.08 [0.00, 0.25] | 0.29 [0.14, 0.45] |
| full R1+R2 | 28 | 0.00 [0.00, 0.00] | 0.21 [0.13, 0.30] | 0.18 [0.04, 0.32] | 0.37 [0.27, 0.47] |

## Dev split

| config | n | v3 binary | v3 claim fraction | v2 binary | v2 claim fraction |
|---|---|---|---|---|---|
| full@R2 | 20 | 0.05 [0.00, 0.15] | 0.23 [0.13, 0.33] | 0.15 [0.00, 0.30] | 0.39 [0.27, 0.50] |
| no-memory@R2 | 20 | 0.05 [0.00, 0.15] | 0.19 [0.10, 0.31] | 0.15 [0.00, 0.30] | 0.33 [0.22, 0.45] |
| no-graph@R2 | 20 | 0.10 [0.00, 0.25] | 0.18 [0.08, 0.30] | 0.05 [0.00, 0.15] | 0.28 [0.18, 0.39] |
| no-live@R2 | 20 | 0.10 [0.00, 0.25] | 0.17 [0.06, 0.30] | 0.15 [0.00, 0.30] | 0.32 [0.19, 0.45] |
| full@R1 | 19 | 0.05 [0.00, 0.16] | 0.31 [0.20, 0.43] | 0.26 [0.11, 0.47] | 0.45 [0.33, 0.57] |
| learn-pass@R2 | 20 | 0.00 [0.00, 0.00] | 0.17 [0.09, 0.27] | 0.10 [0.00, 0.25] | 0.32 [0.20, 0.43] |
| learn-pass@R1 | 19 | 0.05 [0.00, 0.16] | 0.20 [0.12, 0.30] | 0.16 [0.00, 0.32] | 0.39 [0.28, 0.50] |
| full R1+R2 | 39 | 0.05 [0.00, 0.13] | 0.27 [0.19, 0.35] | 0.21 [0.08, 0.33] | 0.42 [0.33, 0.50] |

## Ablations against full@R2

| config | n | v3 flips | v3 McNemar p | v2 flips | v2 McNemar p |
|---|---|---|---|---|---|
| no-memory@R2 | 36 | 1 lost / 1 won | 1.000 | 3 lost / 1 won | 0.625 |
| no-graph@R2 | 36 | 0 lost / 2 won | 0.500 | 3 lost / 0 won | 0.250 |
| no-live@R2 | 36 | 0 lost / 2 won | 0.500 | 2 lost / 1 won | 1.000 |
| learn-pass@R2 | 36 | 1 lost / 0 won | 1.000 | 5 lost / 1 won | 0.219 |

## Agreement

Judge-scored claims only (pre-checked ones excluded): claims with every judge answering 514, answers 223.

| unit | n | Fleiss passing (haiku) | Fleiss all judges | Cohen pairs |
|---|---|---|---|---|
| v3 claim | 514 | - | 0.278 | haiku-llama 0.244; haiku-qwen 0.332; llama-qwen 0.356 |
| v3 answer | 223 | - | 0.128 | haiku-llama 0.063; haiku-qwen 0.136; llama-qwen 0.320 |
| v2 claim (haiku, qwen, all claims) | 999 | - | - | haiku-qwen 0.297 |
| v2 answer (haiku, qwen) | 242 | - | - | haiku-qwen 0.108 |

## Pre-check

485 of 999 claims scored by literals (70 yes, 415 no). Where haiku and qwen agreed with each other (313), the pre-check matched them 247 times.

On the calibration set it covers 20 of 40 pairs and is right on 18 of those (wrong: cal-01, cal-06).

Rescoring wall 1156.7 s; new LLM log lines 2512 (cached calls also log a line).
