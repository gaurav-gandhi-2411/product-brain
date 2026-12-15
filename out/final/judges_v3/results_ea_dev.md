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
| base@R2 | 36 | 0.06 [0.00, 0.14] | 0.20 [0.13, 0.29] | 0.14 [0.03, 0.25] | 0.37 [0.28, 0.46] |
| base@R1 | 31 | 0.03 [0.00, 0.10] | 0.16 [0.10, 0.23] | 0.03 [0.00, 0.10] | 0.34 [0.26, 0.43] |
| ea@R2 | 20 | 0.05 [0.00, 0.15] | 0.19 [0.09, 0.31] | 0.10 [0.00, 0.25] | 0.30 [0.19, 0.42] |
| ea@R1 | 19 | 0.11 [0.00, 0.26] | 0.21 [0.11, 0.33] | 0.11 [0.00, 0.26] | 0.34 [0.21, 0.47] |

## Test split

| config | n | v3 binary | v3 claim fraction | v2 binary | v2 claim fraction |
|---|---|---|---|---|---|
| base@R2 | 16 | 0.06 [0.00, 0.19] | 0.20 [0.09, 0.34] | 0.19 [0.00, 0.38] | 0.38 [0.24, 0.52] |
| base@R1 | 12 | 0.00 [0.00, 0.00] | 0.12 [0.04, 0.20] | 0.00 [0.00, 0.00] | 0.29 [0.17, 0.41] |
| ea@R2 | 0 | - | - | - | - |
| ea@R1 | 0 | - | - | - | - |

## Dev split

| config | n | v3 binary | v3 claim fraction | v2 binary | v2 claim fraction |
|---|---|---|---|---|---|
| base@R2 | 20 | 0.05 [0.00, 0.15] | 0.20 [0.11, 0.32] | 0.10 [0.00, 0.25] | 0.36 [0.24, 0.48] |
| base@R1 | 19 | 0.05 [0.00, 0.16] | 0.19 [0.09, 0.29] | 0.05 [0.00, 0.16] | 0.38 [0.27, 0.48] |
| ea@R2 | 20 | 0.05 [0.00, 0.15] | 0.19 [0.09, 0.31] | 0.10 [0.00, 0.25] | 0.30 [0.19, 0.42] |
| ea@R1 | 19 | 0.11 [0.00, 0.26] | 0.21 [0.11, 0.33] | 0.11 [0.00, 0.26] | 0.34 [0.21, 0.47] |

## Ablations against base@R2

| config | n | v3 flips | v3 McNemar p | v2 flips | v2 McNemar p |
|---|---|---|---|---|---|
| ea@R2 | 20 | 0 lost / 0 won | 1.000 | 1 lost / 1 won | 1.000 |

## Agreement

Judge-scored claims only (pre-checked ones excluded): claims with every judge answering 223, answers 99.

| unit | n | Fleiss passing (haiku) | Fleiss all judges | Cohen pairs |
|---|---|---|---|---|
| v3 claim | 223 | - | 0.146 | haiku-qwen 0.252 |
| v3 answer | 99 | - | 0.039 | haiku-qwen 0.154 |
| v2 claim (haiku, qwen, all claims) | 437 | - | - | haiku-qwen 0.294 |
| v2 answer (haiku, qwen) | 106 | - | - | haiku-qwen 0.189 |

## Pre-check

214 of 437 claims scored by literals (25 yes, 189 no). Where haiku and qwen agreed with each other (156), the pre-check matched them 125 times.

On the calibration set it covers 20 of 40 pairs and is right on 18 of those (wrong: cal-01, cal-06).

Rescoring wall 26.4 s; new LLM log lines 875 (cached calls also log a line).
