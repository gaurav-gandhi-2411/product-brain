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

## Step 2: dev diagnosis

Wrote docs/diagnosis.md from scripts/diagnose_dev.py (writes out/diagnosis_dev.json). Dev split
only: 39 questions, 20 in the R2 runs, 19 in the R1 run. Every loader filters by dev qid first.

Numbers (out/diagnosis_dev.json):

- Failures (claim fraction < 0.7): full@R2 18 of 20, full@R1 18 of 19. Classes, read by hand:
  retrieval_miss 11, over_unknown 5, missed_conflict 3, judge_error 3, wrong_release 0,
  other 14 (incomplete 10, claim_format 3, wrong_claim 1).
- Live: in the full runs 11 of 12 needs_live questions had a live call, against 8 of 27 others.
  29 of 48 live calls were refused with "live budget used: one investigation per question".
  All 11 needs_live failures had a live call.
- Graph (R2, n=20): mean claim fraction 0.36 full vs 0.33 no-graph, binary 0.10 both. Calls,
  retrievals and packed tokens per answer are within noise. tokens_in is not comparable across
  configs (cache share differs).

Top two by count: other (14, mostly incomplete answers) and retrieval_miss (11). Fix candidates
are written up in docs/diagnosis.md and not implemented.

Caveats: one reader for the error labels; n is small; the judges disagree on 15 of the 36
failures. An earlier look at eval/questions.yaml printed a few test-split question and gold
texts (q-002 to q-004) by accident; no test-split answer, trace or score was read.

## Step 4: triager v3

brain/triage3.py: the label is a fixed rule over brain facts, the model only maps the report to a
claim (subject, predicate, expected, reported, keywords, one endpoint with the expected status) and
triage2's gate says whether a live pair is possible. Order: regression (R1 retired fact plus its R2
successor, else a live pair read from observed_response facts), expected (doc or stated-intent fact
matching the reported side), duplicate (issue-evidenced reported_issue fact), else bug_not_regression.
Thresholds and rules are in the module docstring, written before the holdout run. Every bug keeps a
trace (rule, fact ids). Both frozen hashes are checked before any run; the holdout refuses a second run.

Dev set (eval/bugs.json, seen, v1 and v2 results existed): first pass 2/21 (over-fired regression 9 and
expected 5 on generic words, findings rule gave false regressions). I read its traces and changed the
thresholds (MIN_TOPIC 3, MIN_DUP_TOPIC 4, SIDE_MIN 2), paired the static rule, dropped the findings rule,
kept fix prs out of duplicate and added an endpoint check to the live goal. Second pass 10/21 = 47.6%,
majority 11/21, regression recall 0/3, expected 0/4, duplicate 0/3. This is tuned on seen bugs.

Held-out 8, run once after the rule code was committed and pushed (acceb6a; later commits touch report text only): 3/8 = 37.5%, same as the majority
baseline (bug_not_regression or expected, 3 each). No rule fired on any of the 8, so every label was the
default; regression 0/2, expected 0/3, bug_not_regression 3/3 by construction. 3 reproducible reports
ran live pairs, none produced an endpoint difference. n=8 and weak regression labels (see the holdout
README), so this says v3 does not beat the baseline, not more.

Why it does little: the brain has no R1 behaviour fact or intent text for most of these reports, and
live endpoint templates conflate resources (bug-13: parent and comment share {id}, both 404).
Rules are strict enough not to hallucinate, at the price of defaulting.

Cost (calls include investigator steps): dev first pass 133 calls, 10 pairs, 233782 in / 32672 out
tokens, 614 s; dev second pass 183 calls, 15 pairs, 320163 / 52780, 753 s; holdout 47 calls, 3 pairs,
96352 / 9441, 243 s. Report: out/triage3_report.md and .json; out/triage_report.md points to it.
Process note: a concurrent agent's commit swept my staged triage3.py and tests into its commit
(0699d42); content is unchanged.
