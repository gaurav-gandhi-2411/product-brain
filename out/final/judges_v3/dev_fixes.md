# Dev fixes under scoring v3

Mean claim fraction on the 39 dev questions (R2 and R1 runs together). diff is after minus before, paired per question, with a bootstrap 95% CI over questions. v3 is the new method, v2 the old haiku+qwen scoring on the same answers.

| change | decision then | scoring | n | before | after | diff [95% CI] | up / down |
|---|---|---|---|---|---|---|---|
| 3a live budget vs baseline (m6, dev) | reverted at ff021f5 | v2 | 39 | 0.370 | 0.345 | -0.025 [-0.093, +0.041] | 11 / 13 |
| 3a live budget vs baseline (m6, dev) | reverted at ff021f5 | v3 | 39 | 0.195 | 0.158 | -0.038 [-0.113, +0.044] | 5 / 11 |
| fix 1 image call vs 3a | reverted at 10d49c9 | v2 | 39 | 0.345 | 0.318 | -0.028 [-0.104, +0.038] | 7 / 8 |
| fix 1 image call vs 3a | reverted at 10d49c9 | v3 | 39 | 0.158 | 0.150 | -0.008 [-0.091, +0.064] | 6 / 4 |
| fix 2 sub-questions vs 3a | reverted at 53e452c | v2 | 39 | 0.345 | 0.334 | -0.011 [-0.104, +0.077] | 12 / 13 |
| fix 2 sub-questions vs 3a | reverted at 53e452c | v3 | 39 | 0.158 | 0.183 | +0.025 [-0.051, +0.088] | 9 / 4 |
