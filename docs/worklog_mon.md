## Step 4a: held-out bug collection

Built `eval/bugs_holdout.json` (8 items) from usememos/memos, frozen before any triager run.

Queries (all `gh api`, repo usememos/memos):

- `search/issues?q=repo:usememos/memos is:issue is:closed created:>2026-07-26` (183 issues, 2 pages)
- closed-issue comment searches: `duplicate`, `dup of`, `same as #`, `already reported`,
  `tracked in`, `see #`
- merged-PR searches since R1 in title/body: `regress`, `no longer`, `since 26`, `since v0.31`,
  `since 0.31`, `since 0.30`, `worked before`, `used to`, `broke`, `stopped`
- per-issue read: body, comments, timeline cross-references; fix PR bodies; local clone
  `git merge-base --is-ancestor` and `git tag --contains` for introducing commits

Counts: regression 2, expected 3, bug_not_regression 3, duplicate 0. In slice 4 of 8. 21 issues of
`bugs.json` excluded by number; `eval/archive/bugs_v1.json` has no overlap either (test enforces).
No duplicate outside `bugs.json` exists in the window, and the two regressions are weaker than the
ones in `bugs.json` (one main-branch only, one against v0.29.1); see
`eval/bugs_holdout.README.md`.

sha256 (LF-normalised) of `eval/bugs_holdout.json`:
`c91d372e53e511b2524b232a0a3a551a0185bedda3300624426c2d8b0c263fc5`, in
`eval/FROZEN_BUGS_HOLDOUT`. `.gitattributes`: `eval/*` replaced by `eval/**`.

The triager and brain commands were not run on these bugs and their brain knowledge was not read.

Time: about 8 minutes of wall clock by `date` between the first command and this entry (measured
with `date +%s` at start and now, the session clock).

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
