# Worklog

## Step 1: claim-level rescoring

Goal: re-score the five existing M6 runs (m6_r2_full, m6_r2_nograph, m6_r2_nolive,
m6_r2_nomemory, m6_r1_full) at claim level. No agent runs, no agent code touched.

Code: brain/claims.py, `brain rescore`, tests/test_claims.py (commit b75395d). The command takes
`--run LABEL=DIR:RELEASE` (repeatable), `--baseline`, `--combine` and `--stem`, so step 5 can
point it at new run dirs. It refuses to run if eval/gold_claims.yaml does not match
eval/FROZEN_CLAIMS (sha256, CRLF turned into LF).

Method: haiku and local qwen2.5:7b each answer yes/no per gold claim, blind (question, one
claim, cleaned answer). Claim consensus 1 / 0 / 0.5 (split). Answer correct at consensus
fraction >= 0.7, fixed before looking at results.

Run: 723 claims (149 per R2 config, 127 for R1), two judges each, 1685.8 s wall. Fresh LLM
calls from the call log: haiku 650, qwen 631 (plus 73 and 92 cache hits). haiku cost 0.17 USD
(from the cli's reported cost). Nothing cut. Unjudged claims: 0.

Numbers (out/results_claims.json, out/results_claims.md):

| | v1 | v2 |
|---|---|---|
| kappa | 0.314 (answers, 3 labels) | 0.252 claims, 0.161 answers (binary at 0.7) |
| raw agreement | 0.549 | 0.627 claims, 0.691 answers |
| full@R2 accuracy | 0.51 (credit mean) | 0.14 binary, 0.37 claim fraction |
| full@R1 accuracy | 0.45 | 0.03 binary, 0.34 claim fraction |

v1 and v2 accuracy are different scales and cannot be compared directly.

Ablations against full@R2 (McNemar exact, n=36): no-graph 3 lost, 1 won, p=0.625; no-live 2
lost, 1 won, p=1.000; no-memory 0 and 0, p=1.000. No detectable effect at this n.

What it says: claim splitting did not improve judge agreement. haiku is much stricter than qwen
(18% vs 50% of claims present), which pushes the 0.7 binary label to the floor. The mean claim
fraction is the number to read; it is flat across configs.

Not done: no tuning of the threshold or deterministic rules; no repeats of the judges.
out/results_claims.md has a hand-written notes section at the end that `brain rescore` will not
regenerate.
