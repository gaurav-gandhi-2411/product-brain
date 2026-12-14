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
| full@R2 | 36 | 0.06 [0.00, 0.14] | 0.20 [0.13, 0.29] | 0.14 [0.03, 0.25] | 0.37 [0.28, 0.46] |
| no-graph@R2 | 36 | 0.11 [0.03, 0.22] | 0.24 [0.16, 0.34] | 0.08 [0.00, 0.17] | 0.34 [0.26, 0.41] |
| no-live@R2 | 36 | 0.03 [0.00, 0.08] | 0.19 [0.11, 0.27] | 0.11 [0.03, 0.22] | 0.33 [0.24, 0.42] |
| no-memory@R2 | 36 | 0.08 [0.00, 0.19] | 0.27 [0.19, 0.36] | 0.14 [0.03, 0.25] | 0.37 [0.28, 0.46] |
| full@R1 | 31 | 0.03 [0.00, 0.10] | 0.16 [0.10, 0.23] | 0.03 [0.00, 0.10] | 0.34 [0.26, 0.43] |
| full R1+R2 | 67 | 0.04 [0.00, 0.10] | 0.18 [0.13, 0.24] | 0.09 [0.03, 0.16] | 0.36 [0.30, 0.42] |

## Test split

| config | n | v3 binary | v3 claim fraction | v2 binary | v2 claim fraction |
|---|---|---|---|---|---|
| full@R2 | 16 | 0.06 [0.00, 0.19] | 0.20 [0.09, 0.34] | 0.19 [0.00, 0.38] | 0.38 [0.24, 0.52] |
| no-graph@R2 | 16 | 0.06 [0.00, 0.19] | 0.21 [0.10, 0.37] | 0.06 [0.00, 0.19] | 0.34 [0.26, 0.44] |
| no-live@R2 | 16 | 0.06 [0.00, 0.19] | 0.24 [0.12, 0.40] | 0.19 [0.00, 0.38] | 0.41 [0.28, 0.54] |
| no-memory@R2 | 16 | 0.06 [0.00, 0.19] | 0.27 [0.16, 0.39] | 0.19 [0.00, 0.38] | 0.38 [0.26, 0.51] |
| full@R1 | 12 | 0.00 [0.00, 0.00] | 0.12 [0.04, 0.20] | 0.00 [0.00, 0.00] | 0.29 [0.17, 0.41] |
| full R1+R2 | 28 | 0.04 [0.00, 0.11] | 0.17 [0.09, 0.25] | 0.11 [0.00, 0.25] | 0.34 [0.24, 0.44] |

## Dev split

| config | n | v3 binary | v3 claim fraction | v2 binary | v2 claim fraction |
|---|---|---|---|---|---|
| full@R2 | 20 | 0.05 [0.00, 0.15] | 0.20 [0.11, 0.32] | 0.10 [0.00, 0.25] | 0.36 [0.24, 0.48] |
| no-graph@R2 | 20 | 0.15 [0.00, 0.30] | 0.27 [0.15, 0.40] | 0.10 [0.00, 0.25] | 0.33 [0.21, 0.44] |
| no-live@R2 | 20 | 0.00 [0.00, 0.00] | 0.14 [0.05, 0.24] | 0.05 [0.00, 0.15] | 0.26 [0.16, 0.38] |
| no-memory@R2 | 20 | 0.10 [0.00, 0.25] | 0.27 [0.15, 0.40] | 0.10 [0.00, 0.25] | 0.36 [0.24, 0.48] |
| full@R1 | 19 | 0.05 [0.00, 0.16] | 0.19 [0.09, 0.29] | 0.05 [0.00, 0.16] | 0.38 [0.27, 0.48] |
| full R1+R2 | 39 | 0.05 [0.00, 0.13] | 0.20 [0.13, 0.27] | 0.08 [0.00, 0.15] | 0.37 [0.29, 0.45] |

## Ablations against full@R2

| config | n | v3 flips | v3 McNemar p | v2 flips | v2 McNemar p |
|---|---|---|---|---|---|
| no-graph@R2 | 36 | 2 lost / 4 won | 0.688 | 3 lost / 1 won | 0.625 |
| no-live@R2 | 36 | 2 lost / 1 won | 1.000 | 2 lost / 1 won | 1.000 |
| no-memory@R2 | 36 | 0 lost / 1 won | 1.000 | 0 lost / 0 won | 1.000 |

## Agreement

Judge-scored claims only (pre-checked ones excluded): claims with every judge answering 373, answers 161.

| unit | n | Fleiss passing (haiku) | Fleiss all judges | Cohen pairs |
|---|---|---|---|---|
| v3 claim | 373 | - | 0.226 | haiku-llama 0.208; haiku-qwen 0.242; llama-qwen 0.351 |
| v3 answer | 161 | - | 0.144 | haiku-llama 0.072; haiku-qwen 0.162; llama-qwen 0.334 |
| v2 claim (haiku, qwen, all claims) | 723 | - | - | haiku-qwen 0.255 |
| v2 answer (haiku, qwen) | 175 | - | - | haiku-qwen 0.161 |

## Pre-check

350 of 723 claims scored by literals (54 yes, 296 no). Where haiku and qwen agreed with each other (236), the pre-check matched them 192 times.

On the calibration set it covers 20 of 40 pairs and is right on 18 of those (wrong: cal-01, cal-06).

Rescoring wall 869.9 s; new LLM log lines 2109 (cached calls also log a line).
