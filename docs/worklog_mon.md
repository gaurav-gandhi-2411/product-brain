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

## Step 3: fixes on dev

Dev split only (39 questions, 20 at R2 and 19 at R1), config full, `--workers 3`, R2 then R1. Scored with
`brain rescore` into out/results_claims_s3a.json, _s3f1.json, _s3f2.json (judge calls are cached, only new
answers cost calls). Table built by `scripts/s3_table.py`. Baseline is the m6 full runs restricted to dev.
Run dirs: out/eval/dev_s3_3a_r2/r1, dev_s3_f1_r2/r1, dev_s3_f2b_r2/r1.

| variant | n | mean claim fraction | binary at 0.7 | locators_valid | calls/answer | live calls/answer (ran) | wall s (R2+R1) |
|---|---|---|---|---|---|---|---|
| baseline (m6, dev) | 39 | 0.370 | 0.077 (3/39) | 39/39 | 3.77 | 1.23 (0.49) | n/a, cached replay |
| 3a live budget | 39 | 0.345 | 0.077 (3/39) | 39/39 | 3.64 | 0.90 (0.90) | 1014 |
| 3a + fix 1 (image call) | 39 | 0.318 | 0.051 (2/39) | 39/39 | 3.69 | 0.95 (0.95) | 698 |
| 3a + fix 2 (sub-questions) | 39 | 0.334 | 0.077 (3/39) | 39/39 | 3.69 | 0.97 (0.97) | 692 |

Live calls "ran" means not refused. Wall is not comparable across rows: the later runs replayed live
investigator and planner steps from the llm cache, and rescoring overlapped with the f1 and f2 evals.
Fix 2 was evaluated on 3a alone: its first run
(dev_s3_f2_r2/r1) had fix 1 still in, so after reverting fix 1 it was rerun as dev_s3_f2b and the first pair
was never scored.

**3a (kept, commit 1a49880).** The planner is told whether a live investigation is left, live is dropped
from the allowed routes once used, a second live call is allowed (cap 2) with a goal built from the
planner's `missing` list (a live spec with no missing items is dropped), round 1 keeps at most one live
spec, the pre-classifier hint also fires on verify, observe and "actually do/does/happen/work", and the
round 2 and 3 prompt says to route live instead of stopping when a try-it fact is absent or under 0.6.
Mechanically it did what it was meant to: refused live calls went from 0.74 per answer to 0 (0.90 live
calls per answer, all of them ran), calls per answer 3.77 to 3.64. The claim fraction did not improve:
0.370 to 0.345 (R2 20 q: 12 questions moved, 3 up and 9 down, mean -0.079; R1 19 q: +0.032). I kept it
because the task makes it the baseline for fix 1 and because per-question swings on unrelated questions were as large as the effect (I did not measure a
rerun-to-rerun noise floor; q-041 went 1.00 to 0.00 at R1 in both the fix 1 and the fix 2 run, untraced),
but it is not an improvement on this evidence and a decision for you.
The second investigation did not obviously help: needs_live questions (q-049 to q-073) stayed low.

**Fix 1, image call in round 1 for how-do-i questions (reverted, 10d49c9; code was 5ce0b42).** 0.345 to
0.318, binary 3 to 2 of 39. Of the dev procedure questions only q-012 moved up (0.50 to 0.60) and q-013
down (0.50 to 0.38); q-008 and q-011 did not move. The largest movements were on live questions the
change cannot touch, which says the noise floor is larger than the effect.

**Fix 2, sub-questions first and cap 8 claims for 3 or more parts (reverted, 53e452c; code was ec0fed5).**
0.345 to 0.334, binary unchanged at 3 of 39. R2 +0.006 (6 up, 7 down), R1 -0.029 (6 up, 6 down). q-001,
the question the diagnosis named for this class, went 0.33 to 0.00 at R1; q-005 went 0.17 to 0.83.

**Kept at the end:** 3a and 3b (below). **Reverted:** fix 1 and fix 2. locators_valid stayed 39/39 in
every variant.

**3b `brain ask --learn` (commit 0699d42, README 361b7c4).** After a live investigation the observations
are stored as live_observation sources and the findings and observed responses as facts with
created_by=live (`learn.learn_live`, reusing the triage derive rules). Seen at both releases a fact runs
from R1; seen at one release only it is stored for that release, and an R1-only fact as R1..R1, the shape
`update.check_staleness` needs (a test runs the check). A fact already there is not written twice.
Write target: with `--learn` there is no temp copy. It writes to brain.db, or to the working copy given
with `--db`, and it refuses the committed data/brain_public.db with a message to copy it first.
Without `--learn` nothing changed. `--no-memory` still hides created_by live facts (tested). Tests use
fake investigators, no live calls.

Limits of this step: one run per variant, judges disagree a lot, so differences of a few hundredths are
not evidence either way, and only fix-by-fix reverts were possible under the rule. The test split was
not run or read. Process note: while this step ran, another session edited brain/cli.py and committed
triage3 files; my 3b commit 0699d42 carried its staged triage3.py and tests/test_triage3.py by accident
(content unchanged).

## Step 3c and 5: memory protocol and final eval

Partly done. Pass 1 finished and is scored. Pass 2 (full, no-memory, no-graph, no-live on the learned
db) did not finish: the 5-hour usage limit hit during pass 2 (message: resets 1:40pm Asia/Kolkata), after
which every uncached call failed. There is no headline, no ablation table, no McNemar and no memory
effect from this task. Not estimated.

Code: sha 80df912 (adds `eval --learn`, `scripts/run_final.sh`, one test; agent, retrieve, pack, render, llm
untouched). Chain: `scripts/run_final.sh p1`, `p2a`, `p2b`, `rescore`.

Pass 1 (learn while answering), db copy out/eval/brain_learned.db, brain.db and data/brain_public.db not
touched (brain.db: 722 ingest facts, 0 live, unchanged). R2 (36 q) and R1 (31 q) ran at the same time,
3 workers each, so live facts written by one question were visible to later questions of both runs, in
completion order, not a fixed order. Writes were serialised with a lock per process and a retry for the
other process.
- fin_p1_r2: 36 answered, 0 errors, wall 392.9 s, 3.72 calls per question, 206419 tokens in and 2167 out
  per question, 31.1 s mean per question, cache hit rate 0.336.
- fin_p1_r1: 31 answered, 0 errors (10 R2-only questions skipped), wall 306.0 s, 3.68 calls per question,
  98012 in and 1904 out per question, 28.1 s mean, cache hit rate 0.346.
- Facts written created_by=live: 299 (181 at R2, 118 at R1), from 192 live_observation sources.
  Snapshot out/eval/brain_learned_p1.db: 722 ingest, 299 live facts.
- Accuracy (step-1 method, out/final/results_final.json and .md, claim level, 0.7 binary, 2 judges):
  R2 binary 0.11 [0.03, 0.22], claim fraction 0.35 [0.27, 0.43] (n=36); R1 0.13 [0.03, 0.26], 0.35
  [0.26, 0.44] (n=31); all 67: 0.12 [0.04, 0.21], 0.35 [0.29, 0.41]; test split (n=28): 0.11 [0.00, 0.21],
  0.35 [0.26, 0.44]. For orientation only, the M6 full runs (v2 method, out/results_claims.md) were 0.09
  [0.03, 0.16] and 0.36 [0.30, 0.42] on 67. The difference is far inside the intervals, and pass 1 is not
  a held-out comparison anyway.

Pass 2: out/eval/fin_full_r2 has 26 of 36 answers and fin_full_r1 has 26 of 31; the rest are error rows
(usage limit). fin_nomem_r2, fin_nograph_r2, fin_nolive_r2, fin_nomem_r1 are all error rows, nothing
answered. Those partial dirs must not be scored. Rerunning `run_final.sh p2a` and `p2b` after the limit
resets resumes from the answers already written (the db copies out/eval/db_*.db are already made).
The ablation runs finished in seconds because every uncached call failed once the limit was hit. Wall
times above are real model time; about a third of calls were cache hits from earlier runs with identical
prompts, so they understate a cold run.

Not done: the five pass-2 configs, the test-split headline, the ablation table with McNemar and calls and
tokens deltas, and the memory result. When they run, the ablations share the learned db, so no-graph and
no-live are confounded with memory; no-memory isolates memory. Diagnosis reference: docs/diagnosis.md.

## Step 6: docs

Updated docs/design.md (sections 8 to 13, claim-level scoring in 9 and 10, v1 results moved to an appendix in 10) and README.md (results summary, learn, rescore and triage --v3 in the quickstart). No code, tests or results files touched.

Length: docs/design.md is 5197 words by `wc -w` (limit 5200). To fit, sections 1 to 7 were tightened. Numeric tokens of sections 1 to 7 compared with the previous version by script: only one repeat of 1,106 and two bare '2' tokens (from the word R2 in dropped phrases) are gone.

Sources: out/final/results_final.md and .json, out/results.md (v1, appendix), docs/diagnosis.md, out/diagnosis_dev.json, this worklog (steps 1 to 5), out/triage3_report.md, eval/bugs_holdout.README.md, out/token_probe.json, eval/FROZEN_CLAIMS, git log for a941506. Every number in sections 8 to 13 was checked by substring search against these files (plus the earlier committed docs for inherited numbers). The list with a source per number is out/numbers_to_check.md (local, untracked).

Not sourced to a file: the count of four five-hour usage-limit pauses (my own session count, as the doc says). Derived, not read from a file: the claim-fraction differences in the ablation table (differences of rounded means; no paired interval exists in the results), 311 more claims marked present by qwen than haiku (513 minus 202), and the 0.44 CI width.

Cut for length (numbers dropped from the design doc, all still in their source files): v1 per-kind and live-by-reader tables, v1 deterministic-check rates, the v1 flips and test-rerun notes, the dev tuning figures 0.368 and 0.421 and the 8 errors of 20 rerun, token and cost detail of the v1 and v2 triage runs and of the held-out run, the bug-19 and bug-20 token columns, the false correction of fact:304, the masked-token bullet in section 11, and the learn-pass R1 and the three ablation rows of the test-split table.

Inconsistency found: out/final/results_final.md says the full@R2 row carries rows from an earlier pass. For fin_full_r2 that note is correct in substance, though the cited cause is generic text hard-coded in brain/claims.py. run.json says 36 questions, wall 172.0 s, halted false, and answers.jsonl has 36 rows with 0 errors, but out/fin_full_r2.log shows 'resuming: 26 of 36 already answered' and then 'answered 36 of 36'. So 26 rows come from the interrupted pass and only 10 were answered in the final run, and the 172.0 s wall covers those 10. Wall and token columns for full@R2 are not comparable (design.md says so). The step 3c and 5 paragraph above ('Not done: the five pass-2 configs...') is superseded by commit 3607b6f, where all five configs finished.

## Correction (orchestrator)

Step 3 above says 3a was kept. It was reverted at ff021f5 because dev mean claim fraction fell from 0.370 to 0.345. Main carries only 3b (`brain ask --learn`). The final eval in step 3c and 5 ran on that state. Step 3c and 5 "not done" text is superseded by the final results in out/final/results_final.md.

## Step A3: triager held-out diagnosis

Read-only diagnosis of the 8 held-out bugs from the stored v3 traces, scores recomputed from the stored claims against brain.db (no new runs, no live container). Full per-bug blocks in docs/triage_holdout_diagnosis.md.

Root causes (primary): no relevant fact in the brain 7 (hold-02, 03, 04, 05, 06, 07, 08), live repro unavailable 1 (hold-01: UI-only bug, and the pair failed with a docker exit 125, cause not determined), entity matching miss 0. Substring checks for mcp, emoji, postgres, migration, upload, stream, memory, i18n, translat, popover, locale, pdf found 0 facts; sso/oidc 1 to 2 facts, all about public share links.

Decision: dominant cause is not entity matching, so no v3.1 was built, nothing was re-run, and out/triage3_report.md is unchanged. Needed instead: brain coverage of editor input, migrations, SSO linking, deployment storage config, i18n and upload/MCP code, then new unseen bugs. The held-out 8 stay as seen once by v3.

## Step A2: clean runs

R2 scope (36 questions, split all, 1 repeat, 3 workers) as scripts/run_final.sh p2a, each on a fresh copy of its db, no resume rows, code sha 42117c3 or later. All runs: 0 errors, not halted, `brain stats` numbers below.

Cache salt: brain/llm.py mixes env BRAIN_LLM_CACHE_SALT into the cache key only when it is set (commit 42117c3; unset or empty leaves every key unchanged; test in tests/test_llm_cache.py). Runs marked salt rerun1 draw fresh model samples, so their answers can differ from fin_full_r2 and fin_nolive_r2. Differences between a rerun and the original are sampling noise plus, where stated, a db difference.

| run dir | config, db | salt | calls/q | tokens in/out per q | mean wall per answer | run wall | cache hit |
|---|---|---|---|---|---|---|---|
| fin2_full_r2 | full, copy of brain_learned_p1.db (722 ingest, 299 live) | rerun1 | 3.67 | 25379 / 1846 | 50.1 s | 606.3 s | 0.095 |
| fin2_nolive_fresh_r2 | no-live, copy of brain.db (722 ingest, 0 other, checked) | rerun1 | 3.81 | 26349 / 2045 | 28.8 s | 350.0 s | 0.078 |
| fin2_nolive_clean_r2 | no-live, copy of brain.db (checked 0 non-ingest facts) | none | 3.81 | 26241 / 1979 | 1.2 s | 15.2 s | 0.958 |
| fin2_full_prelearn_r2 | full, copy of brain.db (checked 0 non-ingest facts) | rerun1 | 3.78 | 25993 / 2008 | 46.3 s | 567.6 s | 0.223 |

Cache hit is the share of calls in the run's time window found in the cache, from the shared llm log; other processes running at the same time (judging by another agent) can add to the window, so treat it as approximate.

fin2_nolive_clean_r2 is an exact replay: all 36 answers (line and claims) are text-identical to out/eval/m6_r2_nolive, which was already a no-live run on a db with 0 live facts. Its prompts were byte-identical, so the cache returned the old samples; the wall and token columns are replay values, not a cold run. It is a legitimate clean no-live answer set, but not a new sample. fin2_nolive_fresh_r2 is the fresh sample of the same condition.

Labels: old fin_nolive_r2 is 'no-live-with-memory' (no query-time live, but the 299 learned live facts in the db). fin2_nolive_clean_r2 and fin2_nolive_fresh_r2 are no-live without memory. fin2_full_prelearn_r2 is 'full without memory facts', the comparator for them.

Text-identical answers, from answers.jsonl with scripts/noise_floor.py (answer line only / answer line and all claim texts), of 36:
- fin_full_r2 vs fin2_full_r2: 0 / 0
- m6_r2_nolive vs fin2_nolive_clean_r2: 36 / 36
- m6_r2_nolive vs fin2_nolive_fresh_r2: 1 / 0
- fin_nolive_r2 vs fin2_nolive_fresh_r2: 1 / 0
- fin2_full_r2 vs fin2_full_prelearn_r2: 1 / 0 (different db, so not a noise measure)

Not done: no rescoring (claim-level scores come from `brain rescore`); scripts/noise_floor.py takes the rescore json with --a/--b run keys and has been run only for the text counts here, plus a smoke test on results_final.json (full@R2 vs no-memory@R2, not a noise measure).

## Step A1: judge reliability

Re-scoring of existing answers only, no agent runs. Method v3 is `brain rescore --method v3` (module brain/claims_v3.py, pre-check in brain/precheck.py); `brain rescore` without the flag is the old v2 and is unchanged (its haiku+qwen numbers are reproduced inside the v3 outputs: full@R2 0.42, dev baseline 0.370, 3a 0.345, fix 1 0.318, fix 2 0.334, as in the earlier steps). Chain: `scripts/run_judges_v3.sh calibrate | m6 | final | dev`. Outputs in out/final/judges_v3/ (results_m6, results_final, results_dev as .md and .json, calibration.json, dev_fixes.md, decompose.md); out/final/results_final.md is untouched.

**Third judge.** llama3.1:8b through local ollama, same system text, same blind claim prompt, same disk cache (model name is part of the cache key; `llm.ollama_call` got an optional model argument, default unchanged).

**Calibration.** eval/calibration_claims.yaml, built by scripts/build_calibration_claims.py (seed 42, from gold_claims.yaml and the question texts), sha256 c069c206b9e3dbaea28c8befc74bea8f479cb45cc7fa68cb37dd1fc2f4f52971 in eval/FROZEN_CALIB_CLAIMS, committed in 0778990 before any judge saw it. 20 positives (the claim text inside a short paragraph with two filler sentences taken from other questions' question texts) and 20 negatives (10 with one literal swapped: first HTTP status, else PUBLIC/PROTECTED/PRIVATE, else the release; 10 with an unrelated claim of another question as the answer). Transform is documented in the script docstring and per item in the yaml. Gate: accuracy >= 0.85, fixed in the module docstring before the run.

| judge | accuracy | yes on 20 positives | yes on 20 negatives | unanswered |
|---|---|---|---|---|
| haiku | 0.925 (37/40) | 0.85 | 0.00 | 0 |
| qwen2.5:7b | 0.550 (22/40) | 0.10 | 0.00 | 0 |
| llama3.1:8b | 0.750 (30/40) | 0.55 | 0.05 | 0 |

Passed: haiku only. Dropped from the vote: qwen2.5:7b and llama3.1:8b. Source: out/final/judges_v3/calibration.json.

Caveat that matters. On the 20 positives qwen says yes only 2 times, yet on the real answers it said yes to 513 of 999 claims against haiku's 202 (out/results_claims.json, step 1). Its calibration replies read e.g. "Additional questions are asked, not addressing the claim", so the filler sentences (other questions' text) probably hurt it more than anything in real answers does. The calibration is synthetic and the filler format may be harsher than real answers; the gate was applied as fixed, I did not change the filler after seeing results and did not re-run with another format. So qwen's drop is a result of this calibration set, not a proven fact about qwen on real answers.

Consequence: the remaining vote is haiku alone. There is no second judge on the real claims for the vote, so Fleiss' kappa over the passing judges is undefined (one judge). llama and qwen were still run on the real claims, for the agreement tables only.

**Pre-check.** Rules in the precheck.py docstring (literals: HTTP status from a list, PUBLIC/PROTECTED/PRIVATE, release, endpoint path, setting or field name; all literals present means yes, one missing means no, negation near a literal in the claim or in the answer means unsure and goes to the judges; a claim whose only literal is a release is not pre-checked). 134 of the 276 gold claims carry a non-release literal (answer-independent count). Claims it settled on the real answers (claim-answer pairs, not unique claims): m6 350 of 723 (54 yes, 296 no), final 485 of 999 (70 yes, 415 no), dev set 372 of 759 (43 yes, 329 no). On the calibration set it covers 20 of 40 and is right on 18 of those (0.90); the 2 wrong are release swaps (cal-01, cal-06) where the question-text filler contained the other release. Against real answers it is a blunt tool: where haiku and qwen agreed with each other, the pre-check matched them 192 of 236 (m6), 247 of 313 (final), 218 of 260 (dev), i.e. 0.81, 0.79, 0.84 (derived). It says no when the literal is absent even if the answer states the fact in words ("Forbidden"), so some of its 415 and 296 no verdicts are likely misses. Not tuned after seeing results. One bug found and fixed before any real run: a status code at the end of a sentence ("gets 401.") was not recognised as a literal.

**Vote.** Claims the pre-check settled: 1.0 or 0.0. Others: share of passing judges saying yes above half 1.0, below half 0.0, exactly half 0.5 (so with two passing judges a split is 0.5 as before, with one it is that judge's verdict). Answer correct at fraction >= 0.7, unchanged.

**Agreement, old against new.** Judge-scored (not pre-checked) claims; Fleiss over all three judges is a diagnostic only because two of them are dropped. 0.7 bar is not reached anywhere.

| set | claim pairs old (haiku-qwen, all claims) | claim, new subset: n, Fleiss all 3, haiku-qwen, haiku-llama, llama-qwen | answer old (haiku-qwen) | answer new: n, Fleiss all 3, haiku-qwen, haiku-llama, llama-qwen |
|---|---|---|---|---|
| m6 | 0.255 (723) | 373, 0.226, 0.242, 0.208, 0.351 | 0.161 (175) | 161, 0.144, 0.162, 0.072, 0.334 |
| final | 0.297 (999) | 514, 0.278, 0.332, 0.244, 0.356 | 0.108 (242) | 223, 0.128, 0.136, 0.063, 0.320 |
| dev set | 0.282 (759) | 387, 0.199, 0.270, 0.158, 0.319 | 0.135 (184) | 173, 0.151, 0.158, 0.085, 0.337 |

Haiku-qwen kappa on the claims that were not pre-checked is about the same as on all claims (m6 0.242 against 0.255, final 0.332 against 0.297, dev 0.270 against 0.282): near 0.3 at claim level and 0.1 to 0.16 at answer level. Llama agrees with qwen more than with haiku. The judges disagree because they differ in strictness (qwen yes rate far above haiku's), not because a vote is missing.

**Which conclusions changed** (all from the saved results, out/final/judges_v3/*.md, decompose.md):
- Absolute level falls a lot. Final run, full R1+R2 (n=67): mean claim fraction 0.40 [0.33, 0.46] under v2 to 0.24 [0.19, 0.30] under v3, binary 0.19 [0.10, 0.28] to 0.03 [0.00, 0.07]. M6 full R1+R2: 0.36 to 0.18, binary 0.09 to 0.04. Test split final full R1+R2: 0.37 to 0.21, binary 0.18 to 0.00. Cause split (decompose.md, final, full R1+R2, fraction): v2 0.396, haiku only without pre-check 0.229, v3 0.242. So the drop is almost all from dropping qwen, which was the lenient judge; the pre-check on net moves it +0.013 there. The headline accuracy under the old method was inflated by qwen if haiku is the better judge, and that rests on a 40-pair synthetic calibration with n=1 judge left. Treat 0.24 as a floor-ish estimate under one strict judge, not as a measured truth.
- Ablation direction on the final set is the same as before on mean claim fraction: full@R2 0.25 against no-memory 0.17, no-graph 0.21, no-live 0.23, learn-pass 0.19 (v2: 0.42, 0.37, 0.36, 0.36, 0.35). McNemar on the binary label, which sits at the floor under v3 (0 to 3 answers of 36 correct), is p = 1.000, 0.500, 0.500, 1.000 for no-memory, no-graph, no-live, learn-pass (v2: 0.625, 0.250, 1.000, 0.219). No ablation effect is detectable under either method; v3 does not rescue one. Not paired CIs on the fraction; differences are of means.
- Dev-fix revert decisions (out/final/judges_v3/dev_fixes.md, 39 dev questions, paired per question, bootstrap CI 2000 resamples seed 42):

| change vs | v2 before to after, diff [CI], up/down | v3 before to after, diff [CI], up/down | revert survives |
|---|---|---|---|
| 3a vs baseline (m6 dev) | 0.370 to 0.345, -0.025 [-0.093, +0.041], 11/13 | 0.195 to 0.158, -0.038 [-0.113, +0.044], 5/11 | yes in sign, CI spans 0 |
| fix 1 vs 3a | 0.345 to 0.318, -0.028 [-0.104, +0.038], 7/8 | 0.158 to 0.150, -0.008 [-0.091, +0.064], 6/4 | yes in sign, effect about zero |
| fix 2 vs 3a | 0.345 to 0.334, -0.011 [-0.104, +0.077], 12/13 | 0.158 to 0.183, +0.025 [-0.051, +0.088], 9/4 | sign flips, CI spans 0 |

The v2 column reproduces the figures of step 3 exactly (0.370, 0.345, 0.318, 0.334). No interval excludes zero under either method, so no dev decision was ever supported by this data; under v3 the fix 2 revert would have gone the other way on the point estimate. I did not act on it (no code change, nothing re-run); it is a decision for you. Note dev baseline is the m6 full runs, scored with the same calibrated judge as the variants.

**Cost.** Wall: calibration 345.9 s (`time`, real 5m45.9s), rescoring m6 869.9 s, final 1156.7 s, dev 577.9 s (sum 2604.5 s, derived), llama about 1.5 s per call. Fresh llama calls 989 (grep of cached=false in .cache/llm_log.jsonl), of which 40 calibration, 4 for a check of replies, the rest (945, derived) on real claims. Fresh qwen calls since the start: 40 (all calibration, so every real-claim qwen verdict came from the cache). Haiku: 40 fresh calibration calls expected; the log also holds a concurrent agent's calls, so the haiku count is not separable and not measured. No usage-limit errors.

Not done / limits: calibration is one 40-pair synthetic set with one seed; no second filler format; only haiku remains in the vote; the pre-check is untuned and its no-verdicts are unaudited by hand. ruff check on brain and tests is clean; `ruff check` over the whole repo reports 5 existing errors in scripts/diagnose_dev.py, export_public_db.py and token_probe.py that this step did not touch. pytest -q: 292 passed.

## Step A4a: rescore and results

Rescored every run of step A2 and the older ones with `scripts/run_judges_v3.sh a4` (method v3, claims sha 9bd0e87c0bb0, calibration unchanged: haiku passes alone) into out/final/judges_v3/results_a4.json and .md, then built out/final/results_final.md and .json from it with `python scripts/final_report.py` (replaces the earlier v2 file; out/results.md stays v1, out/results_claims.md stays v2 on M6; earlier v3 sets stay in out/final/judges_v3/results_final.md and results_m6.md). The scoring run took 709.3 s and was cache-served for all old answers. Reference for all deltas is full-clean (fin2_full_r2); deltas are paired by question, bootstrap 2000 resamples seed 42, McNemar exact.

Process notes. The first attempt ran qwen and llama at the same time, which made ollama swap models on every call (about 10 s a call), so I stopped it (own PIDs only) and changed rescore_v3 to run llama after the other judges, and to skip llama with `--llama-workers 0`. The a4 run used 0 llama workers to stay inside the deadline, so llama has no verdicts on the new answers and the agreement tables in results_a4 hold haiku and qwen only; the three-judge agreement numbers are the ones in step A1 (judges_v3/results_final.md). The run-notes line in brain/claims.py no longer says the full@R2 row is from an earlier pass; brain/runnotes.py reads the run log (`resuming: X of Y`) and answers.jsonl (`cached_calls` equal to `calls`) and states per run what applies (tests/test_runnotes.py, 6 tests). Not done: llama on the fin2 runs, a clean R1 reference run (so the 67-question rows are the earlier full run), pre-check no-verdicts still unaudited.

Headline, v3 claim fraction (v2 in brackets), n=36, R2, all measured by the rescore:

| config | v3 fraction | v3 binary | delta vs clean ref [95% CI] | McNemar lost/won, p |
|---|---|---|---|---|
| full, clean reference | 0.24 (0.36) | 0.06 | n/a | n/a |
| full-prelearn | 0.19 (0.32) | 0.03 | -0.051 [-0.116, +0.009] | 1/0, 1.000 |
| no-memory | 0.17 (0.37) | 0.03 | -0.070 [-0.156, +0.009] | 2/1, 1.000 |
| no-graph | 0.21 (0.36) | 0.08 | -0.036 [-0.092, +0.018] | 1/2, 1.000 |
| no-live-with-memory | 0.23 (0.36) | 0.08 | -0.018 [-0.081, +0.054] | 1/2, 1.000 |
| no-live-clean (replay of m6) | 0.19 (0.33) | 0.03 | -0.059 [-0.138, +0.018] | 2/1, 1.000 |
| no-live-fresh | 0.17 (0.33) | 0.03 | -0.079 [-0.157, -0.006] | 2/1, 1.000 |
| learn pass | 0.19 (0.35) | 0.00 | -0.053 [-0.130, +0.019] | 2/0, 0.500 |
| full-old (earlier reference) | 0.25 (0.42) | 0.03 | +0.001 [-0.067, +0.068] | 1/0, 1.000 |
| full@R1 / learn pass@R1 (n=31) | 0.24 / 0.18 | 0.03 / 0.03 | n/a (other questions) | n/a |

Test split n=16 full clean 0.28, binary 0.00. All 67 (earlier full R2+R1) 0.24 [0.19, 0.30], binary 0.03 (v2 0.40, 0.19); no clean R1 exists.

Noise floor (v3, 36 identical questions; flips are binary label changes): full earlier vs clean reference 1 flip (0.03), mean abs fraction diff 0.134, signed -0.001; no-live m6 vs fresh sample 2 flips (0.06), abs 0.098, signed -0.020; exact replay m6 vs fin2_nolive_clean 0 flips (36 of 36 texts identical). Different db (full vs full-prelearn, memory effect, not noise): 1 flip, abs 0.113, signed -0.051. Under v2 the same pairs flip 6, 3, 0 and 5 answers (flip rate 0.17, 0.08, 0.00, 0.14). The bound used for 'within noise' is the larger CI half-width of the signed paired difference over the two same-condition pairs, 0.067 (derived from the bootstrap in the report). Per-question movement is about 0.1 in claim fraction between two samples of the same condition, so single-question changes mean nothing.

Conclusions. No ablation has a detectable effect on claim fraction except no-live-fresh (-0.079, CI excludes 0 by 0.006), which is one of seven unadjusted comparisons (about 0.35 expected chance exclusions, derived) and is not confirmed by its twin no-live-clean (-0.059, CI includes 0). Memory shows the same sign everywhere (prelearn -0.05, no-memory -0.07, no-live -0.02 to -0.08) but every interval but one includes 0 and the deltas sit at the noise bound. Binary accuracy is at the floor (0 to 3 of 36 correct, 2 for the reference) so McNemar has no power.

What changed against the earlier published numbers (same ablation runs, old mixed reference fin_full_r2 against the clean one): no-memory was -0.072 [-0.150, -0.007] (interval excluded 0) and is now -0.070 [-0.156, +0.009], so the 'memory helps' reading is no longer detectable; no-graph -0.037 to -0.036, no-live-with-memory -0.019 to -0.018, learn pass -0.054 to -0.053 (all unchanged, still not detectable); the reference itself moved 0.25 to 0.24 (v3) and 0.42 to 0.36 (v2), and the old reference sat +0.059 above the clean one under v2, so the old v2 ablation gaps were partly sampling noise. Cost columns: the clean runs average 3.6 to 3.8 calls and about 25k tokens in per answer; fin_nomem_r2, fin_p1_r2, fin_p1_r1, fin_full_r2 and fin_full_r1 show 69k to 206k tokens in per answer, cause not determined, and are flagged not comparable (resumed or partly cached rows); fin2_nolive_clean_r2 is a replay.

## Step A4b: docs

Rewrote docs/design.md and the README results paragraph from the v3 files only (out/final/results_final.md and .json, out/final/judges_v3/, worklog steps A1, A2, A3, A4a, docs/triage_holdout_diagnosis.md, out/triage3_report.md, eval/FROZEN_CALIB_CLAIMS, out/results.md, out/results_claims.md). No code, test, script or out results file was touched.

Changes. Section 8: held-out triage diagnosis (7 of 8 no relevant fact in the brain, 1 live repro unavailable, 0 entity matching) and why v3.1 was not built. Section 9: calibration set and gate, judge table, the qwen caveat, the literal pre-check (18 of 20 on calibration, 601 of 742 agreement with the judges), the vote rule with the single-judge weakness stated, kappas old and new. Section 10: v3 headline with the clean reference, ablation table against it with paired deltas, McNemar, calls and tokens (n/c where not comparable), noise floor, the plain conclusion, dev fixes under v3, v1 and v2 results moved to the appendix, and why absolute accuracy fell (decompose.md: 0.396, 0.229, 0.242). Section 11 and 13 updated, section 12 reworded.

Length. docs/design.md went from 5,197 words before to 5,492 after (wc -w). To fit I cut older prose: the two wrong-route write-ups, the investigator and conflict write-ups, the delta and rebuild tables (now sentences), the ER diagram attributes (now a short prose list), per-kind and deterministic-check numbers from the old v2 section 10 (the per-answer checks are not summarised in any file I was allowed to use), the by-config v2 diagnosis bullets. No limitation was removed.

Numbers. out/numbers_to_check.md regenerated by a throwaway script in the scratch dir (not committed): every line with a number, each number searched as a whole token in 54 source files. Not sourced by token: 880 (292 + 588, derived) and 2.758 (2.7583 in docs/facts_r1.md, rounded). Derived numbers are marked derived in the text (0.81, 0.35).

Inconsistencies noticed. Step A1 gives the M6 claim kappa as 0.255 (723 pairs) in its table, out/results_claims.md gives 0.252 for the same 723 pairs; design.md uses 0.252 from the results file. The README and design.md still name `claude -p`, which is a command line, not an authorship statement; the README line 'Built with Claude Code as a pair; ...' is the only authorship mention.

## Step B4: qwen calibration without filler

Question: was qwen2.5:7b dropped in step A1 only because of the filler sentences? Re-ran the calibration with the filler removed. eval/calibration_claims_v2.yaml is built by `python scripts/build_calibration_claims.py --no-filler` (same 40 items, ids, seed 42 and constructions as v1, the answer is only the claim text for a positive and only the changed or unrelated claim text for a negative; v1 output is unchanged, its hash still c069c206...). sha256 cee404926c499e891da5cef3257b175dfa3caca758372c07bcc7a9d68978bc7f in eval/FROZEN_CALIB_CLAIMS_V2, committed and pushed in 44c109c (2026-12-14 17:30:14 +05:30) before any judge saw the file. Gate fixed before the run: qwen passes only at accuracy >= 0.85. Same blind prompt, one judge at a time, scripts/run_calibration_v2.py, output out/final/judges_v3/calibration_v2.json.

| judge | accuracy | yes on 20 positives | yes on 20 negatives | unanswered | swap | positive | unrelated | A1 accuracy with filler |
|---|---|---|---|---|---|---|---|---|
| haiku | 0.975 (39/40) | 0.95 | 0.00 | 0 | 10/10 | 19/20 | 10/10 | 0.925 |
| qwen2.5:7b | 0.775 (31/40) | 0.70 | 0.15 | 0 | 9/10 | 14/20 | 8/10 | 0.550 |
| llama3.1:8b | 0.775 (31/40) | 0.75 | 0.20 | 0 | 7/10 | 15/20 | 9/10 | 0.750 |

Result: qwen fails the gate (0.775 < 0.85), so it is not a passing second judge and the agreement run on fin2_full_r2 was not done (no qwen_v2_agreement file). Removing the filler lifted qwen from 0.55 to 0.775 and haiku to 0.975, so the filler hurt qwen, but even on bare claim text qwen misses 6 of 20 positives and says yes to 3 of 20 negatives. The headline stays haiku plus pre-check. Calibration wall 325.3 s, 249 new lines in the llm call log (counts retries; 120 judge-item calls). Not tuned after seeing results.

## Step B2/B3: entity-anchored retrieval

Gate failed on dev, so the retrieval commit was reverted and step 3 (test split) was not run.

Design (fixed before any run, in the module docstring of brain/anchor.py, commit 480aef0, now reverted by 374e423): deterministic entity match over config/entities.yaml (exact alias match plus token-set Jaccard >= 0.6 with at least 2 shared tokens for names of 2 or more content tokens, max 5 entities), release named in the question matched to scope, then up to 24 facts per release (subject, object, one hop) and a text search expanded with aliases (up to 10 per release), merged into the hit pool before round 1. Prompts unchanged. Option `--entity-anchor`, default off; ablation flags kept (tests/test_anchor.py, 9 tests; pytest 307 passed, ruff clean at that commit).

Run: config full, dev split, R2 (20 q) and R1 (19 q), on out/eval/db_ea_dev.db, a copy of brain.db (fact count by created_by checked before the run: ingest 722, no live), no --learn, workers 3, run dirs out/eval/ea_dev_r2 and ea_dev_r1. The first pass hit the 5-hour usage limit (R2 17 of 20 answered, R1 0 of 19); the errored rows were rerun after the reset (resume) and all 39 answered, 0 errors. Scored with `brain rescore --method v3` (scripts/run_judges_v3.sh ea_dev, llama skipped, baseline m6 full dev runs, calibration unchanged). Compared with scripts/ea_compare.py, paired by question, bootstrap 2000 resamples seed 42 (out/final/judges_v3/ea_dev_compare.txt, results_ea_dev.json).

Result (n=39, mean claim fraction): baseline 0.195, anchor 0.200, diff +0.005 [-0.054, +0.065], up 7 / down 8. Gate was delta > +0.067 and CI lower bound > 0: failed on both. Biggest gains q-028 +0.50, q-027 +0.40, q-047 +0.33, q-034 +0.33; biggest drops q-036 -0.33, q-041 -0.33, q-006 -0.25, q-016 -0.25 (single-question moves are about noise size, see step A4a).

Cost of the anchor runs (per answer, mean over 39): 3.82 model calls, 107074 tokens in, 2074 tokens out, 50.8 s wall per answer, run wall 370.5 s for the two runs as the sum of the resumed passes. Extra evidence items added by the anchor: 34.97 on average (answers with no matched entity add 0). Baseline cost columns were not recomputed here (NOT MEASURED).

Notes. No bug was fixed and nothing was tuned after seeing results; the run was not repeated. Two R2 questions failed twice with zero-usage errors right after the limit reset and succeeded on a third resume; the rescore started before that rerun finished, so it was run once more (cached) to reach n=39; the first pass at n=37 gave +0.005 [-0.055, +0.068]. Kept: scripts/ea_compare.py and the ea_dev case in run_judges_v3.sh (commit a4ca96c). Reverted: brain/anchor.py, its tests, the --entity-anchor flag. Not done: step 3 (test split, no-graph, fix and graph effects) by the stop rule.
