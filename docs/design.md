# Design: a release-aware brain for one slice of Memos

I built a knowledge layer for a web product. It reads the docs, the running app, the code, the tests and the issue tracker, keeps what it learned in one SQLite file, and answers questions with evidence and a release number. The product is [Memos](https://github.com/usememos/memos). The slice is memo visibility and sharing. Every number below is measured unless it says otherwise, and points at the artifact that holds it.

## 1. The release pair and the slice

I picked Memos 0.30.0 (R1, released 2026-07-26) and 0.31.0 (R2, released 2026-09-19). There are no 0.31.x patch releases, so R2 bugs are fixed in the 26.x line.

R2 adds spaces, so who can read a memo depends on space membership as well as PRIVATE, PROTECTED and PUBLIC. It also drops the RSS feed, stores the access mode as a setting instead of deriving it from `MEMOS_INSTANCE_URL`, and moves `server/router/api/v1/` to `server/api/v1/`. Four gates for the pick all passed (`docs/decisions.md` D1).

## 2. Sources and ingest

Five source types feed the brain. Ingest is plain code with no model.

| Type | What goes in | R1 count |
|---|---|---|
| doc | 23 pages split on headings | 97 sections |
| code | 46 files, Go chunked by symbol | 382 chunks |
| test | one per `Test...` function, 9 files | 47 |
| issue, pr | keyword and rank selection | 145 issues, 105 PRs |
| ui | Playwright crawl as admin, user and guest, public and private mode | 244 observations |

Counts are from `docs/ingest_r1.md`; the crawl is in `docs/live_r1.md` and D4.

R1 ends at 1,106 sources with the crawl observations and screenshots (D7). R2 has 1,385 (`docs/ingest_r2.md`): 505 unchanged from R1, 880 fresh, 292 changed and 588 added. The other 61 R1 sources are gone.

The code ingester follows renames (D2, D7), or the delta would count 18 renamed files as 18 deletions and 18 additions. Cut at ingest: the mysql and postgres drivers, most of `web/src` (11 hand-picked files), any issue outside a ranked top 70 for extraction, and issue comment threads.

## 3. The model of knowledge

Everything lives in one SQLite file. `node` holds sources (id, type, name, attrs). `fact` holds (subject, predicate, object) triples with a confidence, `valid_from`, `valid_to`, a status and `created_by`. `fact_evidence` links a fact to a source id and a verbatim span, and `conflict` links two facts with the rule applied, a winner and the release. `probe` records a search (question signature, release, sources checked, result), `text_fts` is the full-text index, `source_version` gives each source a release-free key and a content hash, and `update_log` counts what an update did.

A fact without a verbatim evidence span is dropped at ingest, so every statement traces to a source id and a quote. A `not_found` probe records absence ("I looked for a password option on share links and found none"); "I never looked" is no row. The delta engine uses `source_version` to say "unchanged" (D7).

Confidence comes from source type: live and crawl observations 0.95, tests 0.90, code 0.85, docs 0.70, issues 0.50, plus 0.05 per extra agreeing source type, capped at 0.99 (D4). The belief order is live, ui, test, code, docs, issue. `fact.valid_to` is the last release the fact holds, so a fact retired at R1 still answers R1 questions (D8).

## 4. Extraction and canonicalisation

Haiku extracts facts in batched calls, strict JSON out; a `claude -p` call costs 9 to 11 seconds before it does anything (D3). At R1 the first extract returned 402 facts from 488 chunks in 62 batches. Thirteen failed validation, all `span_not_verbatim` (3.2%). The other 389 merged into 276 distinct triples. With 126 crawl facts, from 55 deterministic rules over the crawl's status codes, the db held 406 facts (`docs/facts_r1.md`: 6,274,518 tokens in, 209,422 out, 478.8 s, 2.758 USD notional on the subscription).

Canonicalisation uses a closed vocabulary of 55 entities with aliases, exact duplicate merging, then a haiku pass over (subject, predicate) groups that returns equivalence classes. Guards reject rather than repair: polarity words and number sets must match inside a class (`docs/canon_r1.md`). 406 facts became 357 at R1 (352 after canon, plus 5 doc-versus-app pairs): 11 exact duplicates, then 15 classes merged absorbing 20 facts. I spot-checked 15 of the 26 merged facts, `random.Random(42)`, all correct, but the sample is small and an earlier one had a wrong merge: a canonical phrase dropped the condition "when share_token is sent". The guards check polarity and numbers, not qualifiers.

Facts with evidence from at least two source types, counting only evidence that exists at that release, with issues and PRs as one type (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/rebuild_R2_stats.json`):

| Build | Facts valid | >= 2 source types | >= 3 source types |
|---|---|---|---|
| R1 | 357 | 35 | 10 |
| R2, incremental update | 617 | 34 | 10 |
| R2, full rebuild | 544 | 32 | 11 |

A fact counts if it is valid at the release; its source types are the distinct types of evidence whose source exists at that release (`asof.types_at` in `brain/asof.py`). My target was 15 facts with three or more source types. I missed it (10 at both releases, 11 in the full rebuild) and did not force merges. A fact in a doc and in the code is usually phrased differently, and the closed vocabulary does not cover the keyed audience objects (`guest: yes`, `admin: yes`) behind most visibility claims.

## 5. Conflicts: where the docs disagree with the app

Six doc-versus-app conflicts at R1 (`docs/facts_r1.md`) and two at R2 (`docs/update_r2.md`).

R1: (1) three docs pages say you can disable PUBLIC visibility in instance settings, and the app and code have no such control. (2) `getting-started.mdx` says registration stays disabled; a fresh instance accepts anonymous sign-up (200). (3) `usage/sharing.mdx` says share links sign attachment URLs; the share page asks for the file without a `share_token` and gets 401. (4) The same page says a PRIVATE memo is readable only by its owner; an admin gets 403 directly but can mint a share link and read it. (5) The docs say the share dialog has an "Open image" button; the UI has "Share as image". (6) Detected: the crawl says an admin cannot read a private memo (403), a code chunk says an admin can. The crawl wins by rule. I think both are true, since the code line is about attachments.

R2: (1) `usage/sharing.mdx#safe-sharing-habits` still says to disable public memos in Instance Settings; the app has no such control. (2) `admin/users-roles.mdx` says administration does not grant access to private content; the crawl shows an admin reading a private memo with 200. The ui wins both. The R2 CHANGELOG says admins can now read private memos (docs against docs is skipped by design).

The first conflict pass at R1 reported 41 rows, 35 of them free-text paraphrases. I set `compare: false` on the four free-text predicates, which dropped the false positives and also true ones I cannot detect now; the belief order for intended behaviour never fires, for the same reason. One conflict is not stored: a fresh R2 container started with `MEMOS_INSTANCE_URL` set came up PUBLIC, although the R2 docs say that variable no longer changes access.

## 6. Keeping up: R1 to R2

An update must be cheaper than a rebuild, so I re-extract only changed and added sources (D8). The delta (`docs/delta_r1_r2.md`) is 505 unchanged, 292 changed, 588 added and 61 removed sources. Doc sections are 52 / 40 / 158 / 5, code symbols 212 / 128 / 313 / 51, tests 35 / 7 / 53 / 5, ui observations 195 / 49 / 10 / 0, screenshots 11 / 66 / 0 / 0, issues 0 / 0 / 16 / 0 and pull requests 0 / 2 / 38 / 0 (unchanged / changed / added / removed).

The rules. An R1 fact whose source has an unchanged R2 twin stays valid with an evidence row on the twin. Changed and added sources are extracted as at R1. A triple equal to a fact valid at R2 extends it; any other is new, with `valid_from=R2`. An R1 fact left with no evidence at R2 is a retirement candidate, rescued if canon merges it with a new fact; the rest get `valid_to=R1` and `status=retired`.

Counts (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/update_R2_cold.json`): 357 facts valid at R1 and 617 at R2, of which 252 are carried over and 365 are new. There were 111 retirement candidates, 6 rescued by canon and 105 retired, 31 with a replacement on the same subject and predicate. An admin reading a private memo is retired at R1 (facts 274, 275) and current at R2 (113, 779).

Incremental update against a full rebuild at R2, each run once, the rebuild on a copy of the db with an empty LLM cache (`out/rebuild_R2_stats.json`): 86 calls against 107 (19.6% saving), 698.5 s against 837.0 s (16.5%), 4.005 against 4.543 USD notional (11.8%).

The saving is modest: about 70% of the R2 sources are new or changed, and a batch costs about 100k input tokens of fixed CLI context whether full or not.

The staleness guard (`tests/test_staleness.py`) checks that no current fact lacks evidence at its latest release, that as-of queries filter correctly both ways, and that every retired fact has `valid_to=R1` and an R1 evidence row. Violations on the real db: 0, 0 and 0.

By exact normalised triple, 212 of 617 incremental facts are in the full db (0.344) and 212 of 544 full facts are in the incremental db (0.390) (`out/compare_R2.json`). That says more about the extractor than the update, since two haiku runs phrase most facts differently. **I did not measure semantic agreement**, so I cannot claim the incremental db matches the full rebuild. Confidence is recomputed at the newest release, so R1 queries see the R2 value for facts that live on (TODO in D8).

## 7. The agent

One retrieval agent owns routing and sufficiency.

```mermaid
flowchart TD
    Q[question] --> PRE[pre-classifier: time scope, live cue, conflict cue, roles]
    PRE --> PLAN[planner and sufficiency check, sonnet]
    PLAN -->|enough| VAL
    PLAN -->|routes| ROUTES
    subgraph ROUTES[routes, up to 3 rounds]
        G[graph]
        T[text]
        I[image]
        C[code_rg]
        L[live]
    end
    ROUTES --> PLAN
    PLAN -->|3 rounds used| VAL
    VAL[validator: ids exist, release matches, every claim cited, else unknown]
    VAL --> ANS[answer, unknown with missing items, or conflict note]
```

The pre-classifier is plain code. The planner decides routes and sufficiency in one call, for at most three rounds. Graph holds facts and probes, text is full-text search over sources, image is crawl screenshots and routes, code_rg is `rg` over the slice at the tag, and live is the Playwright investigator, which runs last in a round so it can use endpoint strings from retrieved code, docs and tests. An unsupported sentence becomes "unknown" with a list of what is missing. The prompts forbid prior knowledge of the product; I cannot prove the model uses none.

### The live investigator

For "what happens if" questions that stored evidence cannot answer, the agent calls an investigator (`docs/live_investigator.md`). It acts on a fresh Memos container with only the users seeded: one Sonnet call per step, at most 8 steps, through Playwright, with allow-lists and an origin guard in code. Page text goes through `brain.redact.mask` first. It never writes `brain.db`.

Two real runs, no cache hits: R1, a private memo read by bob and guest, 4 steps and 46.6 s (bob 403, guest 401, as expected); R2, a public memo, guest, flip access, 8 steps and 104.3 s. The R2 run was an honest partial: it found no field to flip access with, and said so. A model step took 10.1 to 19.2 s. The investigator cannot click, type, or wait for an element, so a UI-only flow is out of reach.

### Two real wrong first routes

Two dev traces (run dir not shipped; these figures are not in any file in the repo) show a wrong first code route. In q-028 the route guessed an identifier, got 0 hits and wrote no `not_found` probe (`absent_probe` 0.0 in the baseline); the graph and image routes carried the gold answer in 3 calls and 39.2 s. In q-034 it returned `MemoService` rows, not `MemoShare` (4 calls, 50.09 s). A symbol lookup before `rg` would fix both; not built.

## 8. Consumers: routing, test author and triager

Both consumers use the brain only, under hard token budgets: 3,000 tokens for the test author, 1,500 per report for the triager. `brain testgen` writes a Playwright test for a feature, runs it against R2, and gets one repair round.

**Routing in use** (dev split, 39 questions; `docs/diagnosis.md`). The agent gets one live investigation per question, so 17 of the 28 live calls in full@R2 and 12 of 20 in full@R1 were refused. Live ran on 11 of 12 `needs_live` questions against 8 of 27 others.

**The triager** (`brain triage`) labels a bug report duplicate, regression (cites an R1 fact and the R2 change) or expected. v1 packs brain context and labels in one call. v2 reserves 40 percent of the budget for doc facts and reproduces gated bugs live on R1 then R2. In v3 (`--v3`) the model only maps the report to a claim, and a fixed rule labels it. Its first pass on the 21 dev bugs scored 2/21, over-firing on generic words. I tightened the thresholds (MIN_TOPIC 3, MIN_DUP_TOPIC 4, SIDE_MIN 2) and reached 10/21, tuned on seen bugs, then fixed them before the held-out run. On the held-out 8, run once, v3 scored 3/8, the majority baseline. No rule fired, so every label was the default (regression recall 0/2, expected 0/3). v3 does not beat a constant guess.

**Why no rule fired (`docs/triage_holdout_diagnosis.md`).** I recomputed each rule's score for the 8 reports from the stored claims, read-only. In 7 of 8 the cause is "no relevant fact in the brain" (editor input, migrations, SSO account linking, deployment storage config, i18n strings, upload path, MCP tools). In 1, a live repro was unavailable (hold-01: a UI-only bug, and the container start exited 125, cause not determined). Entity matching was the primary cause in 0. Substring checks for mcp, emoji, postgres, migration, upload, stream, memory, i18n, translat, popover, locale and pdf found no fact (a sweep of those strings, not proof of absence). Where a fact exists it is about another thing (hold-04 matched on the word "link"), so fuzzy matching would only add collisions. So I did not build v3.1 and re-ran nothing. It would take brain coverage beyond the visibility and sharing slice, then new unseen bugs, since these 8 were seen once.

## 9. Evaluation

### The question set

Sixty-seven questions in seven kinds, frozen before any tuning: live 20, adversarial 9, conflict 9, change 8, behaviour 7, procedure 7 and unknown 7 (`eval/questions.yaml`). `eval/FROZEN` holds the sha256 `ab3529b89b13840b26add7b7dae17af28247ef4af7430668be7c294394452781`. The split is `eval/split.yaml`, 39 dev and 28 test, `random.Random(42)`, stratified by kind. I tuned on dev only and read no test output before the final run.

My first set was written by an executor that could read `brain.db`, so gold answers could echo the brain. I threw it away (`eval/archive/`). A separate executor that saw only the upstream repos, GitHub and running containers wrote the second.

### The leak check, and where it missed

A separate verifier checked the 20 live-kind questions against `brain.db` read-only (`eval/leak_check.yaml`). The first draft failed: the R1 crawl had scripted the share lifecycle, so four of five R1-only live questions were answerable from stored rows. The author revised twice; I froze it. On the 12 R1-side live questions, "reader" asks whether a competent reader could answer from stored rows, "strict" whether every claim is literally in a retrieved row. Not answerable scores 1, partial 0.5, answerable 0, target 7 of 12. Reader: 2, 6 and 4, tally 5.0, missed. Strict: 3, 8 and 1, tally 7.0, met. The 8 R2-only live questions score 0.5 (reader) and 3.5 (strict). I missed my own target by the harsher reading and stopped revising rather than shape the questions to the brain.

### The triage sets

The first dev set had 13 bugs and one regression, so "never say regression" scored 12 of 13. I rebuilt it (`eval/bugs.json`, sha256 `c1ac51e8...8de6`, 21 real reports): 11 `bug_not_regression`, 4 `expected`, 3 `duplicate`, 3 `regression`. The majority class is 11 of 21, 52%. I reproduced the three regressions on running containers (`eval/bug_repro/`): #6419, #6399 and #6603. **None is in the visibility slice.** I searched for in-slice ones (237 commits by title, 135 merged PR bodies, about 30 issue keywords, release notes); those I found were already broken at R1. With no 0.31.x, "regression" means against R1 facts. Two duplicates are off-slice and two `expected` labels rest on soft evidence (`eval/bugs.README.md`).

v2 and v3 were designed after I saw v1 on these 21, so I collected a held-out set once the design was fixed (`eval/bugs_holdout.json`, `eval/FROZEN_BUGS_HOLDOUT`, frozen before any run): 8 reports, 2 regression, 3 expected, 3 bug_not_regression, 0 duplicate, 4 in the slice. It is weak: #6316 was fixed inside one release candidate and reported against main, #6119 regressed against v0.29.1, not R1, and no item ran live.

### Scoring: claim level (v3)

Scoring changed twice. v1 graded whole answers with two judges (`out/results.md`). v2 split the gold answers into claims, judged by haiku and qwen2.5:7b (`out/results_claims.md`, M6 runs). v3 is the headline and adds a calibration gate and a literal pre-check.

- **Gold claims.** Each gold answer is split into atomic claims (`eval/gold_claims.yaml`), written from the gold answers alone, blind to system answers (commit a941506), then frozen (`eval/FROZEN_CLAIMS`, sha256 `9bd0e87c0bb0...`). `brain rescore` refuses to run on a mismatch.
- **Judges see** the question, one claim and the answer text, never the config or the gold answer. An answer is correct at a claim fraction of 0.7 or more, fixed before I saw results.
- **Calibration.** A judge must pass a set I built before judging: 40 pairs (`eval/calibration_claims.yaml`, seed 42, from the gold claims). 20 positives are a claim inside a short paragraph with two filler sentences from other questions. 20 negatives are 10 with one literal swapped (a status, a visibility or a release) and 10 with an unrelated claim. Sha256 `c069c206...2971` in `eval/FROZEN_CALIB_CLAIMS`, committed (0778990) before any judge saw it. The gate is accuracy of 0.85, written in the module docstring before the run.

| Judge | Accuracy | Yes on 20 positives | Yes on 20 negatives | Result |
|---|---|---|---|---|
| haiku | 0.925 (37/40) | 0.85 | 0.00 | passes |
| llama3.1:8b | 0.750 (30/40) | 0.55 | 0.05 | dropped |
| qwen2.5:7b | 0.550 (22/40) | 0.10 | 0.00 | dropped |
 I then re-ran the calibration without the filler (`eval/calibration_claims_v2.yaml`, frozen in 44c109c before any judge saw it; `out/final/judges_v3/calibration_v2.json`): qwen2.5:7b scores 0.775 (31/40), llama3.1:8b 0.775, haiku 0.975 (39/40). The filler explains part of qwen's drop but not all, qwen is still below the 0.85 gate fixed in advance, and haiku plus the pre-check stays the single judge.
- **Caveat on qwen** (`out/final/judges_v3/calibration.json`). It said yes to only 2 of 20 positives, yet on real answers it said yes to 513 of 999 claims against haiku's 202. Its replies suggest the filler sentences threw it more than real answers do. The set is synthetic and I applied the gate as fixed, without changing the filler or rerunning another format. So qwen's drop is a result of this set, not a proven fact about qwen on real answers.
- **Literal pre-check** (`brain/precheck.py`, plain code). It settles a claim from literals in the claim: an HTTP status, PUBLIC, PROTECTED or PRIVATE, a release, an endpoint path, a setting or field name. All present in the answer means yes, one missing means no, a negation nearby means unsure and goes to the judge. A claim whose only literal is a release is not pre-checked. On calibration it covers 20 of 40 pairs and is right on 18 (the 2 wrong are release swaps). On the final rescore it settled 1,119 of 2,318 claim-answer pairs (156 yes, 963 no); where haiku and qwen agreed (742), it matched them 601 times (0.81, derived). It says no when the literal is absent even if the answer states the fact in words, so some no verdicts are probably misses. I have not audited them by hand or tuned it on results.
- **Vote.** A pre-checked claim scores 1 or 0; any other scores the passing judge's verdict. Only haiku passed, so the vote is haiku plus the pre-check. **No second judge remains on real claims, and I count that as a weakness**: one 40-pair synthetic set is all that backs haiku's strictness.
- **Agreement, kappas.** v1 0.314 (answers, 175). v2 on the M6 runs: claim 0.252 (723 pairs, recomputed from `out/results_claims.json`; some generated files print 0.255, untraced and unused), answer 0.161. v2 on the final runs: claim 0.297 (999), answer 0.108 (242). Fleiss over three judges, on claims the pre-check did not settle (final): claims 0.278 (514), answers 0.128 (223); pairwise haiku-qwen 0.332, haiku-llama 0.244, llama-qwen 0.356. Nothing reaches 0.7. The judges differ in strictness.
- **Tests.** CIs are bootstrap, 2,000 resamples of questions, seed 42, paired by question for deltas. Binary labels use exact two-sided McNemar.

## 10. Results

Source: `out/final/results_final.md` and `.json` (v3); run dirs not shipped, numbers in `out/final/results_final.md`. This is LLM-judged against frozen claims, not ground truth, and the absolute level rests on one judge (haiku). Binary accuracy sits at the floor, so read the claim fraction. Brackets are 95% CIs. **The metric changed from v1 to v2 to v3, so numbers from different versions are not comparable.**

### Headline (v3)

| Set | n | Claim fraction | Binary |
|---|---|---|---|
| full R1+R2, test split (earlier full run) | 28 | 0.21 [0.13, 0.30] | 0.00 [0.00, 0.00] |
| full R1+R2, all questions (earlier full run) | 67 | 0.24 [0.19, 0.30] | 0.03 [0.00, 0.07] |
| full@R2, clean reference, all | 36 | 0.24 [0.16, 0.32] | 0.06 [0.00, 0.14] |
| full@R2, clean reference, test | 16 | 0.28 [0.17, 0.39] | 0.00 [0.00, 0.00] |

The 28-question test number is for the earlier full run (`fin_full_r2` plus `fin_full_r1`, 26 of its 36 R2 rows resumed from an interrupted pass). A clean R1 reference does not exist, so no clean 67-question number exists. The clean reference `fin2_full_r2` covers R2 questions only, in one invocation, none resumed.

**Why accuracy fell from v2.** On the final full run, all 67, the mean claim fraction was 0.396 under v2, 0.229 under haiku alone with no pre-check, and 0.242 under v3 (`out/final/judges_v3/decompose.md`). Almost the whole drop (0.40 to 0.24) is dropping qwen, the lenient judge; the pre-check moves it by +0.013. Answers did not get worse; the ruler got stricter.

### Ablations against the clean reference (R2, 36 questions)

Deltas are paired by question against `fin2_full_r2`. McNemar counts questions the reference got right and the config wrong, against the reverse. Calls and tokens in are per answer; `n/c` marks runs that were replayed, partly cached or resumed, which are not comparable (run notes in `out/final/results_final.md`).

| Config | Claim fraction | Delta vs reference [CI] | Lost / won, McNemar p | Calls | Tokens in |
|---|---|---|---|---|---|
| full, clean reference | 0.24 | | | 3.64 | 24,897 |
| full-prelearn (no learned facts) | 0.19 | -0.051 [-0.116, +0.009] | 1 / 0, 1.000 | 3.78 | 25,993 |
| no-memory (learned db) | 0.17 | -0.070 [-0.156, +0.009] | 2 / 1, 1.000 | 3.69 | n/c |
| no-graph | 0.21 | -0.036 [-0.092, +0.018] | 1 / 2, 1.000 | 3.83 | 26,509 |
| no-live-with-memory | 0.23 | -0.018 [-0.081, +0.054] | 1 / 2, 1.000 | 3.75 | 26,080 |
| no-live-clean (replay of M6) | 0.19 | -0.059 [-0.138, +0.018] | 2 / 1, 1.000 | 3.81 | n/c |
| no-live-fresh | 0.17 | -0.079 [-0.157, -0.006] | 2 / 1, 1.000 | 3.81 | 26,349 |
| learn pass | 0.19 | -0.053 [-0.130, +0.019] | 2 / 0, 0.500 | 3.72 | n/c |
| full-old (earlier reference, same condition) | 0.25 | +0.001 [-0.067, +0.068] | 1 / 0, 1.000 | 3.61 | n/c |

Binary accuracy is 0 to 3 questions correct of 36 (2 for the reference), so McNemar has almost no power. Older runs read 69k to 206k tokens in per answer against about 25k for the clean runs. I have not explained that, so I compare no tokens or wall time across those rows. No-live-clean replays M6 exactly (36 of 36 identical); no-live-fresh is a fresh sample.

**Noise floor.** Same condition twice, differing only in model samples. Full, earlier reference against clean reference: 1 of 36 binary labels flipped (0.03), mean absolute difference 0.134 in claim fraction per question, mean signed difference -0.001. No-live, M6 run against fresh sample: 2 flips (0.06), 0.098, -0.020. Two samples of one condition differ by about 0.1 per question. An exact replay flipped 0 (36 of 36 identical), which checks the harness, not the noise. My bound is the larger CI half-width of the signed same-condition difference, 0.067, from one extra sample per pair, which is thin.

**What the ablations show.** No ablation effect is detectable, with one exception: no-live-fresh, whose CI excludes 0 by 0.006 while its twin no-live-clean does not (+0.018). It is one of seven unadjusted comparisons, so about 0.35 intervals would exclude 0 by chance (7 x 0.05, derived). With Bonferroni over the seven, none is significant, including no-live-fresh (wider intervals not recomputed). I do not read it as an effect of removing live. The memory deltas all share one sign (prelearn -0.051, no-memory -0.070, no-live -0.018 to -0.079), but every other interval includes 0 and the sizes sit at the noise bound. The earlier "no-memory" interval that excluded 0 (-0.072 [-0.150, -0.007], old reference) no longer does against the clean reference. Under v2 the old reference sat +0.059 above the clean one, so old gaps were partly sampling noise.

From the dev diagnosis (`docs/diagnosis.md`, v2 scoring): full minus no-graph is +0.034 claim fraction on 20 dev questions. The learn pass wrote 299 live facts (181 at R2, 118 at R1) from 192 `live_observation` sources, on questions later scored, so learned facts are not held out. Of 39 dev answers, 36 fell under 0.7; by hand, one reader: retrieval_miss 11, other 14, over_unknown 5, missed_conflict 3, judge_error 3. The limit is evidence the agent cannot reach and answers that drop claims, not the parts I ablated.

### Agent fixes, rescored under v3

I rejected three dev changes under v2 (section 11). Rescoring the same 39 dev questions under v3, paired, with 95% CIs (`out/final/judges_v3/dev_fixes.md`):

| Change | v2 diff [CI] | v3 diff [CI] |
|---|---|---|
| 3a live budget vs baseline | -0.025 [-0.093, +0.041] | -0.038 [-0.113, +0.044] |
| fix 1 image call vs 3a | -0.028 [-0.104, +0.038] | -0.008 [-0.091, +0.064] |
| fix 2 sub-questions vs 3a | -0.011 [-0.104, +0.077] | +0.025 [-0.051, +0.088] |

Every interval includes 0 under both methods, so no dev decision was ever statistically supported. Under v3 the sign of fix 2 flips; it stays reverted. A later entity-anchored retrieval step (about 35 extra evidence items per answer) failed its dev gate, fixed in advance at delta > +0.067 with CI above 0: +0.005 [-0.054, +0.065], n=39 (0.195 to 0.200, `out/final/judges_v3/ea_dev_compare.txt`). Reverted; test split not run.

### Triage

Source: `out/triage3_report.md`. On the 21 seen bugs: v1 11/21 = 52.4%, v2 10/21 = 47.6%, v3 10/21 = 47.6%, majority baseline (always `bug_not_regression`) 11/21 = 52.4%. Held-out 8, v3 only: 3/8 = 37.5%, baseline 3/8.

Recall on the 21 (v1 / v2 / v3): regression 0.00 / 0.00 / 0.00 (3 bugs), expected 0.00 / 0.00 / 0.00 (4), duplicate 0.33 / 0.33 / 0.00 (3), bug_not_regression 0.91 / 0.82 / 0.91 (11). v1 failed because issue and PR rows took 38 to 88 percent of the 1,500-token budget (`docs/triage_diagnosis.md`). The triager's value is not demonstrated.

### Live findings, a correction, test generation

Sources: `out/m5_demo.md`, `out/m5_retriage.json`, `out/tests/RUN.md`. The v2 triage run wrote 106 facts with `created_by='live'` (39 retired at R1, 24 open from R1, 43 from R2). Rerunning bug-19 and bug-20 skipped the live look (8 calls and 26.0 s became 1 call and 3.6 s; 11 calls and 62.9 s became 1 call and 0.2 s, a cache hit). `brain correct` on q-006 moved the answer toward gold but not to right. Test generation passed on attempt 1 in 6.1 s for one feature, which says nothing about a pass rate.

### Appendix: v1 and v2 results (superseded, different metrics)

**v1** (`out/results.md`): the same 67 questions, two blind judges, whole answers, kappa 0.314 over 175 answers. Accuracy: full@R2 0.51, no-graph 0.53, no-live 0.50, no-memory 0.50, full@R1 0.45, full R1+R2 0.48, test split 0.52; 35 of the 67 combined answers were disputed. On the R1 dev baseline (`out/eval/dev_base_r1/det_scores.json`) `recall_cited` was 0.302 against `recall_retrieved` 0.917: the agent often retrieves the gold source and does not cite it.

**v2** (haiku and qwen, split counts 0.5), claim fraction [95% CI] and binary. M6 runs (`out/results_claims.md`), 36 questions at R2: full 0.37 [0.28, 0.46] and 0.14, no-graph 0.34 [0.26, 0.41] and 0.08, no-live 0.33 [0.24, 0.42] and 0.11, no-memory 0.37 [0.28, 0.46] and 0.14. Full R1+R2, 67 questions: 0.36 [0.30, 0.42] and 0.09. Final runs (v2 columns of `out/final/results_final.md`), full R1+R2: test split (28) 0.37 [0.27, 0.47] and 0.18 [0.04, 0.32]; all 67 0.40 [0.33, 0.46] and 0.19 [0.10, 0.28]. Against the old reference the v2 ablation fractions were full@R2 0.42, no-memory 0.37, no-graph 0.36, no-live 0.36 and learn pass 0.35, McNemar p 0.625, 0.250, 1.000 and 0.219 (worklog step A1).

## 11. Scope: what I cut

- **Procedure replay.** The replayer that runs a saved procedure with no planning call is not built, so the seven `procedure` questions test what the agent knows, not what it saved.
- **Three repeats cut to one.** Each config ran once. The only noise measure is one extra sample for two conditions (section 10).
- **Agent fixes, all reverted.** I tried three changes on dev only (`docs/worklog_mon.md` step 3; v2 baseline claim fraction 0.370 over 39 questions). A live budget cut refused live calls from 0.74 per answer to 0, but the fraction fell to 0.345, so I reverted it (ff021f5). Image search in round 1 gave 0.318 (reverted, 10d49c9), listing sub-questions first 0.334 (reverted, 53e452c). No fix ran on test. Section 10 rescores all three under v3.
- **Memory, `brain ask --learn`.** Built and kept (0699d42): live findings are stored as facts with `created_by=live`, and `--no-memory` hides them. Measured effect: none detectable.
- **Usage-limit pauses and token burn.** The build hit repeated usage-limit pauses. Probable cause: every `claude -p` call carried the harness context (`out/token_probe.json`). Before, haiku took 84,976 to 98,421 input tokens for a tiny prompt and sonnet 98,398 to 98,402; after a strict-config flag set and a clean working directory (99ffc73), haiku 648 to 651 and sonnet 629. Notional costs above (2.758, 4.005, 4.543 USD) and `docs/update_r2.md` token counts include that overhead.
- Not attempted: whole-product coverage, image embeddings, multi-tenant serving, a UI, the mysql and postgres drivers.

## 12. Another week

1. **More noise samples**: three runs per config and a clean R1 reference.
2. **A second judge validated on real answers**, hand labels on disputed answers, and a calibration set with another filler format to test the qwen result.
3. **Test agent fixes on a held-out split**: a second live investigation, and a symbol-aware code route that writes `not_found` probes.
4. **Semantic agreement between update and rebuild**, from 100 hand-labelled facts.
5. **Triager.** Brain coverage beyond the visibility and sharing slice, then new unseen bugs including duplicates and clean regressions.
6. **A procedure replayer, then an investigator that can click.**

## 13. What I do not defend

- **A single judge.** Haiku alone votes on real claims, validated only on a 40-pair synthetic set whose filler format drove part of qwen's 0.550 (0.775 without filler, still below the gate). Judges disagree (claim kappa 0.297, answer kappa 0.108 under v2).
- **Absolute accuracy.** 0.24 depends on one strict judge and an unaudited pre-check. Only differences under one method mean anything.
- **The three dev fixes.** None was ever statistically supported, the anchored-retrieval try failed its gate too, and the sign of fix 2 flips under v3. I did not re-adopt it.
- **The held-out triage set.** Seen once, weak labels, no duplicate, no live repros, and v3 does not beat the majority baseline.
- **The noise floor** is one extra sample for two conditions. **No clean R1 reference** exists: the 67-question and test-split numbers are the earlier full run, 26 of whose R2 rows were resumed.
- **Token columns on older runs** read 69k to 206k per answer against about 25k. I have not explained why.
- **The memory ablation.** The learn pass ran on the questions later scored, so learned facts are not held out.
- **Small n.** 67 questions, 28 in test, about 4 per kind. One question looks like an effect.
- **The canon spot check** (15 of 15), which I graded myself, and **the leak check**, which missed the reader target.
- **Cross-source agreement.** Only 34 of 617 R2 facts have two or more source types.
- **Shared model family.** Extractor and answer model are one family, so a shared bias would not show.
