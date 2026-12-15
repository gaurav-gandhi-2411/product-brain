# Design: a release-aware brain for one slice of Memos

I built a knowledge layer for a web product. It reads the docs, the running app, the code, the tests and the issue tracker, keeps what it learned in one SQLite file, and answers questions with evidence and a release number. The product is [Memos](https://github.com/usememos/memos). The slice is memo visibility and sharing. Every number below is measured unless it says otherwise, and points at the artifact that holds it.

| Brief item | Where it is |
|---|---|
| 6 Agent decomposition: roles, boundaries, what each sees and hands over, deterministic or LLM and why, one agent or several | section 7, up to "The live investigator" |
| 7 Knowledge schema with justification: node and edge types, how the 5 sources connect, fact lifetime, modelling absence, justified against queries actually run | section 3 (sources in section 2) |
| 8 Routing: how the agent chooses graph, text, image, code or live; two questions where the first route was wrong | section 7, "Two real wrong first routes" |
| 9 Enough, or not enough: when it stops, says unknown, asks a human, and what it asks | section 7, "Enough, or not" |
| 10 Whom to believe: the rule, and one real conflict as the brain recorded it | section 3 (the rule) and section 5 |
| 11 Change: what is recomputed or retired, how I know nothing stale survived, cost against a rebuild | section 6 |
| 12 Memory: what is kept and in what form, finding to fact, repeated investigation to procedure, removing a wrong memory | section 7, "Memory" |
| 13 Eval approach: how I know an answer is right, 100 runs on one question, how the set avoids flattering the system | section 9 (results in section 10) |
| 14 Scope decisions: cut, went deep, why | section 11 |
| 15 Another week: three things, in order, with reasoning | section 12 |

## 1. The release pair and the slice

I picked Memos 0.30.0 (R1, released 2026-07-26) and 0.31.0 (R2, released 2026-09-19). There are no 0.31.x patch releases, so R2 bugs are fixed in the 26.x line.

R2 adds spaces, so who can read a memo depends on space membership as well as PRIVATE, PROTECTED and PUBLIC. It also drops the RSS feed, stores the access mode as a setting instead of deriving it from `MEMOS_INSTANCE_URL`, and moves `server/router/api/v1/` to `server/api/v1/`. Four gates for the pick all passed (`docs/decisions.md` D1).

## 2. Sources and ingest

Five source types feed the brain. Ingest is plain code with no model.

| Type | What goes in | R1 count |
|---|---|---|
| doc | 23 pages split on headings | 97 sections |
| code | 46 files, Go chunked by symbol | 391 chunks |
| test | one per `Test...` function, 9 files | 47 |
| issue, pr | keyword and rank selection | 145 issues, 105 PRs |
| ui | Playwright crawl as admin, user and guest, public and private mode | 244 observations |

Counts are from `docs/ingest_r1.md`, except code: that report says 382 chunks, counted after the first ingest. The db now holds 391 R1 code sources, which `docs/facts_r1.md` also uses. I did not record why nine were added later. The crawl is in `docs/live_r1.md` and D4.

R1 ends at 1,106 sources (391 code, 97 doc, 145 issue, 105 pr, 47 test, 244 ui, 77 screenshot) with the crawl observations and screenshots (D7). R2 has 1,385 (`docs/ingest_r2.md`): 505 unchanged from R1, 880 fresh, 292 changed and 588 added. The other 61 R1 sources are gone.

The code ingester follows renames (D2, D7), or the delta would count 18 renamed files as 18 deletions and 18 additions. Cut at ingest: the mysql and postgres drivers, most of `web/src`, issues outside a ranked top 70, and comment threads.

## 3. The model of knowledge

Everything lives in one SQLite file. `node` holds sources (id, type, name, attrs). `fact` holds (subject, predicate, object) triples with a confidence, `valid_from`, `valid_to`, a status and `created_by`. `fact_evidence` links a fact to a source id and a verbatim span, and `conflict` links two facts with the rule applied, a winner and the release. `probe` records a search and its result, `text_fts` is the full-text index, and `source_version` gives each source a release-free key and a content hash.

A fact without a verbatim evidence span is dropped at ingest, so every statement traces to a source id and a quote. A `not_found` probe records absence ("I looked for a password option on share links and found none"); "I never looked" is no row.

Confidence comes from source type: live and crawl observations 0.95, tests 0.90, code 0.85, docs 0.70, issues 0.50, plus 0.05 per extra agreeing source type, capped at 0.99 (D4). The belief order is live, ui, test, code, docs, issue: when two sources disagree, the higher one wins. `fact.valid_to` is the last release the fact holds, so a fact retired at R1 still answers R1 questions (D8).

The nodes are sources (doc, code, test, issue, pr, ui observation, screenshot) and the two releases. The only edges are `fact_evidence`, which joins a fact to every source that states it, `conflict` and `fact_merge`; that is how the five source types meet. Two queries the agent actually runs justify the shape. The as-of filter, `valid_from IN (R1..release) AND (valid_to IS NULL OR valid_to IN (release..))`, is `valid_sql` in `brain/asof.py` (used by `brain/facts.py`, checked by `tests/test_staleness.py`). The absence lookup, `SELECT ... FROM probe WHERE release = ?` matched on question terms, is `Retriever._probes` in `brain/retrieve.py`; it tells "I looked, found none" from "I never looked".

## 4. Extraction and canonicalisation

Haiku extracts facts in batched calls, strict JSON out; a `claude -p` call costs 9 to 11 seconds before it does anything (D3). At R1 the first extract returned 402 facts from 488 chunks in 62 batches. Thirteen failed validation, all `span_not_verbatim` (3.2%). The other 389 merged into 276 distinct triples. With 126 crawl facts, from 55 deterministic rules over the crawl's status codes, the db held 406 facts (`docs/facts_r1.md`; 276 plus 126 is 402, and I did not trace the other 4).

Canonicalisation uses a closed vocabulary of 55 entities with aliases, exact duplicate merging, then a haiku pass over (subject, predicate) groups that returns equivalence classes. Guards reject rather than repair: polarity words and number sets must match inside a class (`docs/canon_r1.md`). The 406 are not the input to canon: I re-extracted with the 55-entity map first, which gave 383. Then 11 exact duplicates merged (372), and 15 model classes absorbed 20 facts (352). The conflict stage added 5 doc-versus-app pairs: 357 at R1. I spot-checked 15 of the 26 merged facts, `random.Random(42)`, all correct, but an earlier sample had a wrong merge that dropped the condition "when share_token is sent". The guards check polarity and numbers, not qualifiers.

Facts with evidence from at least two source types, counting only evidence that exists at that release, with issues and PRs as one type (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/rebuild_R2_stats.json`):

| Build | Facts valid | >= 2 source types | >= 3 source types |
|---|---|---|---|
| R1 | 357 | 35 | 10 |
| R2, incremental update | 617 | 34 | 10 |
| R2, full rebuild | 544 | 32 | 11 |

Source types are counted by `asof.types_at` in `brain/asof.py`. My target was 15 facts with three or more source types. I missed it (10 at both releases, 11 in the full rebuild) and did not force merges. A fact in a doc and in the code is usually phrased differently, and the closed vocabulary does not cover the keyed audience objects (`guest: yes`, `admin: yes`) behind most visibility claims.

## 5. Conflicts: where the docs disagree with the app

Six conflicts at R1, five doc-versus-app and one code-versus-app (`docs/facts_r1.md`), and two doc-versus-app at R2 (`docs/update_r2.md`).

R1: (1) three docs pages say you can disable PUBLIC visibility in instance settings, and the app and code have no such control. (2) `getting-started.mdx` says registration stays disabled; a fresh instance accepts anonymous sign-up (200). (3) `usage/sharing.mdx` says share links sign attachment URLs; the file request without a `share_token` gets 401. (4) The same page says a PRIVATE memo is readable only by its owner; an admin gets 403 directly but can mint a share link and read it. (5) The docs name an "Open image" button; the UI has "Share as image". (6) Code versus app: the crawl says an admin cannot read a private memo (403), a code chunk says an admin can. The crawl wins; I think both are true.

R2: (1) `usage/sharing.mdx#safe-sharing-habits` still says to disable public memos in Instance Settings; the app has no such control. (2) `admin/users-roles.mdx` says administration does not grant access to private content; the crawl shows an admin reading a private memo with 200. The ui wins both. The R2 CHANGELOG says admins can now read private memos (docs against docs is skipped by design).

How one is stored, the PUBLIC-disable conflict (1), as the row in `data/brain_public.db` table `conflict`:

| fact_a | fact_b | rule_applied | winner | release |
|---|---|---|---|---|
| 15 | 380 | doc-vs-app: ui observation beats docs | 380 | R1 |

Fact 15 is "public can_be_disabled_in instance settings: yes", from the docs. Fact 380 is the same triple with "no", from five admin settings pages of the crawl. The note column keeps the three doc locations. The same pair is stored again at R2 under the belief-order rule, with 380 the winner.

The first conflict pass at R1 reported 41 rows, 35 of them free-text paraphrases. I set `compare: false` on the four free-text predicates, which dropped the false positives and also true ones I cannot detect now. One conflict is not stored: a fresh R2 container started with `MEMOS_INSTANCE_URL` set came up PUBLIC, although the R2 docs say that variable no longer changes access.

## 6. Keeping up: R1 to R2

An update must be cheaper than a rebuild, so I re-extract only changed and added sources (D8). The delta (`docs/delta_r1_r2.md`) is 505 unchanged, 292 changed, 588 added and 61 removed sources, split by kind in that doc.

The rules. An R1 fact whose source has an unchanged R2 twin stays valid, with an evidence row on the twin. Changed and added sources are extracted as at R1. A triple equal to a fact valid at R2 extends it; any other is new, with `valid_from=R2`. An R1 fact left with no evidence at R2 is a retirement candidate, rescued if canon merges it with a new fact; the rest get `valid_to=R1`.

Counts (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/update_R2_cold.json`): 357 facts valid at R1 and 617 at R2, of which 252 are carried over and 365 are new. There were 111 retirement candidates, 6 rescued by canon and 105 retired, 31 with a replacement on the same subject and predicate. An admin reading a private memo is retired at R1 (facts 274, 275) and current at R2 (113, 779).

Incremental update against a full rebuild at R2, each run once, the rebuild on a copy of the db with an empty LLM cache (`out/rebuild_R2_stats.json`): 86 calls against 107 (19.6% saving), 698.5 s against 837.0 s (16.5%), 4.005 against 4.543 USD notional (11.8%).

The saving is modest: about 70% of the R2 sources are new or changed, and each batch carries about 100k tokens of fixed CLI context.

The staleness guard (`tests/test_staleness.py`) checks that no current fact lacks evidence at its latest release, that as-of queries filter correctly both ways, and that every retired fact has `valid_to=R1` and an R1 evidence row. Violations on the real db: 0, 0 and 0.

By exact normalised triple, 212 of 617 incremental facts are in the full db (0.344) and 212 of 544 full facts are in the incremental db (0.390) (`out/compare_R2.json`). **I did not measure semantic agreement**, so I cannot claim the incremental db matches the full rebuild. Confidence is recomputed at the newest release, so R1 queries see the R2 value for facts that live on (TODO in D8).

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

The pre-classifier is plain code. The planner decides routes and sufficiency in one call, for at most three rounds. Graph holds facts and probes, text is full-text search over sources, image is crawl screenshots and routes, code_rg is `rg` over the slice at the tag, and live is the Playwright investigator, which runs last in a round so it can use endpoint strings from retrieved code, docs and tests. The prompts forbid prior knowledge of the product; I cannot prove the model uses none.

### Deterministic and model

One agent owns routing and sufficiency because splitting them into a chain of prompts would lose the evidence seen so far; the test author and triager are separate only because they must depend on the brain's interface alone. Each hands over structured output: facts with verbatim spans, observations, or an answer with cited ids.

Code does ingest, the delta, crawl rules, pre-classification, packing, validation, scoring and the staleness guard. A model does only language work: extraction (haiku), planning, answering, the live investigator, the test author and triage labels (sonnet), and judging (haiku). The extractor sees a batch of chunks. The retrieval agent sees the question, tool results and its own trace. The investigator sees the goal and the page text. The test author and triager see only packed brain context, never the raw repos. A judge sees the question, one claim and the answer.

### The live investigator

For "what happens if" questions that stored evidence cannot answer, the agent calls an investigator (`docs/live_investigator.md`). It acts on a fresh Memos container with only the users seeded: one Sonnet call per step, at most 8 steps, through Playwright, with allow-lists and an origin guard in code. Page text goes through `brain.redact.mask` first. It never writes `brain.db`.

Two real runs, no cache hits: R1, a private memo read by bob and guest, 4 steps and 46.6 s (bob 403, guest 401, as expected); R2, a public memo, guest, flip access, 8 steps and 104.3 s. The R2 run was an honest partial: it found no field to flip access with, and said so. The investigator cannot click or type, so a UI-only flow is out of reach.

### Enough, or not

After each round the planner says whether the results answer the question for every release in scope, or show the thing is absent (a `not_found` probe). It cannot stop in round 1, and it stops after round 3 whatever it has. A repeated route and query is skipped. Then code checks the answer. A claim with no valid evidence id, or with confidence under 0.6, is dropped; an answer left with no claim becomes "unknown" and lists what is missing.

The agent asks a human only when two sources of the same rank disagree and nothing outranks them, such as two pieces of code with different rules for one case and no live run of that case. It writes an A and a B, and code forces this when the answer cites an equal-rank conflict, so it never settles one by picking a side. Real example, q-058 on R2 (`out/traces/ask_human_q-058.json`): the invite step failed live (404 and 501); a test line said a signed-in non-member can see a Space-placed memo, while the access code and docs said no. The agent asked: "A: A signed-in non-member (carol) can see a Space-only memo. B: Only active Space members can see it, so carol cannot." I did not check which is right.

### Memory

I keep facts, in the same db. With `brain ask --learn`, the observations of a live run become `live_observation` sources, and its findings and responses become facts with `created_by='live'`, confidence 0.95, valid from the release where they were seen (both releases: R1 onward; R1 only: R1 to R1). A stored fact is not written twice, and each carries its observation ids as evidence, so the staleness guard covers it. I keep no procedure: the replayer for a saved step list is cut (section 11), so the agent remembers what it saw, not how it got there.

Wrong memory leaves in two ways. `brain correct` retires the fact (valid R1 to R1) and writes a fact with `created_by='correction'` from R2. A new release retires facts whose evidence is gone (section 6). `--no-memory` hides live facts.

Numbers (`out/m5_demo.md`, `out/m5_retriage.json`). The v2 triage run wrote 106 live facts (39 retired at R1, 24 open from R1, 43 from R2); the learn pass on the eval questions wrote 299. Rerunning two bugs skipped the live look: 8 calls and 26.0 s became 1 and 3.6 s; 11 calls and 62.9 s became 1 and 0.2 s (a cache hit). Correcting fact 140 moved q-006 toward the gold answer, not to right. The eval effect is not detectable (section 10).

### Two real wrong first routes

Two dev traces (`out/traces/dev_base_r1/q-028.jsonl` and `q-034.jsonl`; calls and wall time in `out/final/dev_base_r1_det_scores.json`) show a wrong first code route. In q-028 the route guessed an identifier, got 0 hits and wrote no `not_found` probe (the baseline's `absent_probe` is 0.0); the graph and image routes carried the gold answer in 3 calls and 39.2 s. In q-034 the first `rg` returned `MemoService.CreateMemoShare` rows, not `MemoShare` (4 calls, 50.09 s). Later rounds re-queried with `MemoShare` and the status came out "unknown", which matches the gold. A symbol lookup before `rg` would fix both; not built.

## 8. Consumers: routing, test author and triager

Both consumers use the brain only, under hard token budgets: 3,000 tokens for the test author, 1,500 per report for the triager. `brain testgen` writes a Playwright test for a feature, runs it against R2, and gets one repair round. It passed on attempt 1 in 6.1 s for one feature (`out/tests/RUN.md`), which says nothing about a pass rate.

**Routing in use** (dev split, 39 questions; `docs/diagnosis.md`). Live ran on 11 of 12 `needs_live` questions and 8 of 27 others. One investigation per question means 17 of 28 live calls in full@R2 were refused.

**The triager** (`brain triage`) labels a bug report duplicate, regression (cites an R1 fact and the R2 change) or expected. v1 packs brain context and labels in one call. v2 reserves 40 percent of the budget for doc facts and reproduces gated bugs live. In v3 (`--v3`) the model only maps the report to a claim, and a fixed rule labels it. Its first pass on the 21 dev bugs scored 2/21; I tightened the thresholds on seen bugs and reached 10/21. On the held-out 8, run once, v3 scored 3/8, the majority baseline: no rule fired. v3 does not beat a constant guess.

**Why no rule fired (`docs/triage_holdout_diagnosis.md`).** I recomputed each rule's score for the 8 reports, read-only. In 7 of 8 the cause is "no relevant fact in the brain" (editor input, migrations, SSO linking, storage config, i18n, upload path, MCP tools). In 1, a live repro was unavailable (the container start exited 125, cause not determined). Entity matching was the cause in 0. A substring sweep found no fact on a dozen topics (not proof of absence). I did not build v3.1.

## 9. Evaluation

### The question set

Sixty-seven questions in seven kinds, frozen before any tuning: live 20, adversarial 9, conflict 9, change 8, behaviour 7, procedure 7 and unknown 7 (`eval/questions.yaml`). `eval/FROZEN` holds the sha256 `ab3529b89b13840b26add7b7dae17af28247ef4af7430668be7c294394452781`. The split is `eval/split.yaml`, 39 dev and 28 test, `random.Random(42)`, stratified by kind. I tuned on dev only and read no test output before the final run.

The brief names six kinds of question. They overlap, so the counts do not sum to 67. Each count is computed from `eval/questions.yaml`:

| Brief kind | Rule | Count |
|---|---|---|
| Joins 3 or more source types | distinct `gold_evidence` types (doc, code, app, pr, issue) at least 3 | 25 |
| Scoped in time | `release_scope` is R1 | 31 |
| Changed R1 to R2 | kind `change` or scope R1->R2, each counted once | 10 (8 change, 2 live) |
| Docs and app disagree | kind `conflict` | 9 |
| Only answerable live | kind `live`, all with `needs_live` true | 20 |
| Unknown | kind `unknown`, expected behaviour unknown | 7 |

My first set was written by an executor that could read `brain.db`, so gold answers could echo the brain. I threw it away (`eval/archive/`). The second came from an executor that saw only the upstream repos, GitHub and running containers.

### The leak check, and where it missed

A separate verifier checked the 20 live-kind questions against `brain.db` read-only (`eval/leak_check.yaml`). The first draft failed: the R1 crawl had scripted the share lifecycle, so four of five R1-only live questions were answerable from stored rows. The author revised twice; I froze it. On the 12 R1-side live questions, scoring not answerable 1, partial 0.5 and answerable 0, the target was 7. A "reader" test (could a competent reader answer?) tallied 5.0, a miss; a "strict" test (is every claim literally in a retrieved row?) tallied 7.0. I stopped revising rather than shape questions to the brain.

### The triage sets

The first dev set had 13 bugs and one regression, so "never say regression" scored 12 of 13. I rebuilt it (`eval/bugs.json`, sha256 `c1ac51e8...8de6`, 21 real reports): 11 `bug_not_regression`, 4 `expected`, 3 `duplicate`, 3 `regression`. The majority class is 11 of 21, 52%. I reproduced the three regressions on running containers (`eval/bug_repro/`): #6419, #6399 and #6603. **None is in the visibility slice.** The in-slice candidates I found were already broken at R1. With no 0.31.x, "regression" means against R1 facts. Two duplicates are off-slice and two `expected` labels rest on soft evidence (`eval/bugs.README.md`).

v2 and v3 were designed after I saw v1 on these 21, so I collected a held-out set once the design was fixed (`eval/bugs_holdout.json`, `eval/FROZEN_BUGS_HOLDOUT`, frozen before any run): 8 reports, 2 regression, 3 expected, 3 bug_not_regression, 0 duplicate, 4 in the slice. It is weak: two items are not clean regressions against R1, and no item ran live.

### Scoring: claim level (v3)

Scoring changed twice. v1 graded whole answers with two judges (`out/results.md`). v2 split the gold answers into claims, judged by haiku and qwen2.5:7b (`out/results_claims.md`, M6 runs). v3 is the headline and adds a calibration gate and a literal pre-check.

- **Gold claims.** Each gold answer is split into atomic claims (`eval/gold_claims.yaml`), written from the gold answers alone, blind to system answers (commit a941506), then frozen (`eval/FROZEN_CLAIMS`, sha256 `9bd0e87c0bb0...`). `brain rescore` refuses to run on a mismatch.
- **Judges see** the question, one claim and the answer text, never the config or the gold answer. An answer is correct at a claim fraction of 0.7 or more, fixed before I saw results.
- **Calibration.** A judge must pass a set I built before judging: 40 pairs (`eval/calibration_claims.yaml`, seed 42, from the gold claims). 20 positives are a claim inside a short paragraph with two filler sentences. 20 negatives are 10 with one literal swapped (a status, a visibility or a release) and 10 with an unrelated claim. Sha256 `c069c206...2971` in `eval/FROZEN_CALIB_CLAIMS`, committed (0778990) before any judge saw it. The gate is accuracy of 0.85, written in the module docstring before the run. Results are in the tables below the list.
- **Caveat on qwen** (`out/final/judges_v3/calibration.json`). It said yes to only 2 of 20 positives, yet on real answers it said yes to 513 of 999 claims against haiku's 202. Without the filler (second table) qwen rose to 0.775, still below the gate, so the filler explains part of its drop, not all. Its behaviour on real answers is not validated.
- **Literal pre-check** (`brain/precheck.py`, plain code). It settles a claim from its literals (a status, a visibility, a release, an endpoint path, a setting name): all present in the answer means yes, one missing means no, a negation nearby goes to the judge. On calibration it covers 20 of 40 pairs and is right on 18 (the 2 wrong are release swaps). On the final rescore it settled 1,119 of 2,318 claim-answer pairs (156 yes, 963 no); where haiku and qwen agreed (742), it matched them 601 times (0.81, derived). It says no when the literal is absent even if the answer states the fact in words, so some no verdicts are probably misses. I did not audit them.
- **Vote.** A pre-checked claim scores 1 or 0; any other scores the passing judge's verdict. Only haiku passed, so the vote is haiku plus the pre-check. **No second judge remains on real claims, and I count that as a weakness.**
- **Agreement, kappas.** v1 0.314 (answers, 175). v2 on the M6 runs: claim 0.252 (723 pairs, recomputed from `out/results_claims.json`), answer 0.161. v2 on the final runs: claim 0.297 (999), answer 0.108 (242). Fleiss over three judges, on claims the pre-check did not settle (final): claims 0.278 (514), answers 0.128 (223). Nothing reaches 0.7.
- **Tests.** CIs are bootstrap, 2,000 resamples of questions, seed 42, paired by question for deltas. Binary labels use exact two-sided McNemar.

Calibration, 40 pairs, with filler (`out/final/judges_v3/calibration.json`):

| Judge | Accuracy | Yes on 20 positives | Yes on 20 negatives | Result |
|---|---|---|---|---|
| haiku | 0.925 (37/40) | 0.85 | 0.00 | passes |
| llama3.1:8b | 0.750 (30/40) | 0.55 | 0.05 | dropped |
| qwen2.5:7b | 0.550 (22/40) | 0.10 | 0.00 | dropped |

Calibration without the filler (`eval/calibration_claims_v2.yaml`, frozen in 44c109c before any judge saw it; `out/final/judges_v3/calibration_v2.json`):

| Judge | Accuracy | Result |
|---|---|---|
| haiku | 0.975 (39/40) | passes |
| qwen2.5:7b | 0.775 (31/40) | below the gate |
| llama3.1:8b | 0.775 (31/40) | below the gate |

### One question, 100 runs

I ran no question 100 times, so I do not know the spread for one question. A cache replay is identical (36 of 36). A fresh sample of the same condition differs by 0.134 claim fraction per question on average, and 1 of 36 binary labels flipped (section 10). The `claude -p` calls carry no seed from my wrapper (seed and temperature are set only on the local judge, `brain/llm.py`), and a live route starts a fresh container, so repeats vary. With 100 runs I would report, per question, the share with the same status and the spread of the claim fraction.

## 10. Results

Source: `out/final/results_final.md` and `.json` (v3); run dirs are not shipped. This is LLM-judged against frozen claims, not ground truth, and rests on one judge (haiku). Binary accuracy sits at the floor, so read the claim fraction. Brackets are 95% CIs. **The metric changed from v1 to v2 to v3, so numbers from different versions are not comparable.**

### Headline (v3)

| Set | n | Claim fraction | Binary |
|---|---|---|---|
| full R1+R2, test split (earlier full run) | 28 | 0.21 [0.13, 0.30] | 0.00 [0.00, 0.00] |
| full R1+R2, all questions (earlier full run) | 67 | 0.24 [0.19, 0.30] | 0.03 [0.00, 0.07] |
| full@R2, clean reference, all | 36 | 0.24 [0.16, 0.32] | 0.06 [0.00, 0.14] |
| full@R2, clean reference, test | 16 | 0.28 [0.17, 0.39] | 0.00 [0.00, 0.00] |

The 28- and 67-question numbers are for the earlier full run (`fin_full_r2` plus `fin_full_r1`, 26 of its 36 R2 rows resumed from an interrupted pass); no clean R1 reference exists. The clean reference `fin2_full_r2` covers R2 only, in one invocation, none resumed.

**Why accuracy fell from v2.** On the final full run, all 67, the mean claim fraction was 0.396 under v2, 0.229 under haiku alone, and 0.242 under v3 (`out/final/judges_v3/decompose.md`). Almost the whole drop is dropping qwen, the lenient judge; the pre-check adds +0.013. Answers did not get worse; the ruler got stricter.

### Ablations against the clean reference (R2, 36 questions)

Deltas are paired by question against `fin2_full_r2`. Calls and tokens in are per answer; `n/c` marks runs that were replayed, partly cached or resumed (run notes in `out/final/results_final.md`).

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

Binary accuracy is 0 to 3 questions correct of 36 (2 for the reference), so McNemar has almost no power. Older runs read 69k to 206k tokens in per answer against about 25k for the clean runs, unexplained, so I compare no tokens or wall time across those rows. No-live-clean replays M6 exactly; no-live-fresh is a fresh sample.

**Noise floor.** Same condition twice, differing only in model samples. Full, earlier reference against clean reference: 1 of 36 binary labels flipped, mean absolute difference 0.134 in claim fraction per question, mean signed difference -0.001. No-live, M6 run against fresh sample: 2 flips, 0.098, -0.020. An exact replay flipped 0, which checks the harness, not the noise. My bound is the larger CI half-width of the signed same-condition difference, 0.067, from one extra sample per pair, which is thin.

**What the ablations show.** No ablation effect is detectable, with one exception: no-live-fresh, whose CI excludes 0 by 0.006 while its twin no-live-clean does not (+0.018). It is one of seven unadjusted comparisons, so about 0.35 intervals would exclude 0 by chance (7 x 0.05, derived). With Bonferroni over the seven, none is significant, including no-live-fresh (wider intervals not recomputed). I do not read it as an effect of removing live. The memory deltas all share one sign (-0.018 to -0.079), but every other interval includes 0 and the sizes sit at the noise bound. An earlier "no-memory" interval that excluded 0 no longer does against the clean reference, so old gaps were partly noise.

**Retrieval is not the bottleneck.** On the R1 dev baseline (19 questions, deterministic scores, `out/final/dev_base_r1_det_scores.json`), `recall_retrieved` is 0.917 and `recall_cited` 0.302. The agent retrieves the gold source and does not cite it, so the loss is in answer synthesis. That fits the anchored-retrieval result below: about 35 more evidence items per answer moved the claim fraction by +0.005.

From the dev diagnosis (`docs/diagnosis.md`, v2 scoring): full minus no-graph is +0.034 claim fraction on 20 dev questions. Of 39 dev answers, 36 fell under 0.7; by hand, one reader: retrieval_miss 11, other 14, over_unknown 5, missed_conflict 3, judge_error 3. The limit is answers that drop claims, and evidence the agent cannot reach, not the parts I ablated.

### Agent fixes, rescored under v3

I rejected three dev changes under v2 (section 11). Rescoring the same 39 dev questions under v3, paired, with 95% CIs (`out/final/judges_v3/dev_fixes.md`):

| Change | v2 diff [CI] | v3 diff [CI] |
|---|---|---|
| 3a live budget vs baseline | -0.025 [-0.093, +0.041] | -0.038 [-0.113, +0.044] |
| fix 1 image call vs 3a | -0.028 [-0.104, +0.038] | -0.008 [-0.091, +0.064] |
| fix 2 sub-questions vs 3a | -0.011 [-0.104, +0.077] | +0.025 [-0.051, +0.088] |

Every interval includes 0 under both methods, so no dev decision was ever statistically supported. Under v3 the sign of fix 2 flips; it stays reverted. Entity-anchored retrieval (about 35 extra evidence items per answer) failed its dev gate, fixed in advance at delta > +0.067 with CI above 0: +0.005 [-0.054, +0.065], n=39 (`out/final/judges_v3/ea_dev_compare.txt`). Reverted.

### Triage

Source: `out/triage3_report.md`. On the 21 seen bugs: v1 11/21, v2 10/21, v3 10/21, majority baseline (always `bug_not_regression`) 11/21. Held-out 8, v3 only: 3/8, baseline 3/8.

Recall on the 21 (v1 / v2 / v3): regression 0 / 0 / 0 (3 bugs), expected 0 / 0 / 0 (4), duplicate 0.33 / 0.33 / 0 (3), bug_not_regression 0.91 / 0.82 / 0.91 (11). Not demonstrated.

### Appendix: v1 and v2 results (superseded, different metrics)

**v1** (`out/results.md`): the same 67 questions, two blind judges, whole answers, kappa 0.314 over 175 answers. Accuracy: full@R2 0.51, no-graph 0.53, no-live 0.50, no-memory 0.50, full@R1 0.45.
**v2** (haiku and qwen, split counts 0.5), claim fraction [95% CI] and binary. M6 runs (`out/results_claims.md`), 36 questions at R2: full 0.37 [0.28, 0.46], no-graph 0.34, no-live 0.33, no-memory 0.37. Final runs (v2 columns of `out/final/results_final.md`), all 67: 0.40 [0.33, 0.46]. The v2 ablations are in `docs/worklog_mon.md`, step A1.

## 11. Scope: what I cut

- **Where I went deep.** The visibility slice across five source types, the live investigator, and change tracking from R1 to R2 with a staleness guard. Everything else was cut to fund those.
- **Procedure replay.** The replayer that runs a saved procedure with no planning call is not built, so the seven `procedure` questions test what the agent knows, not what it saved.
- **Three repeats cut to one.** Each config ran once. The only noise measure is one extra sample for two conditions (section 10).
- **Agent fixes, all reverted.** Three dev-only changes (`docs/worklog_mon.md` step 3; v2 baseline 0.370): a live budget cut gave 0.345 (reverted, ff021f5), image search in round 1 0.318 (10d49c9), sub-questions first 0.334 (53e452c). None ran on test.
- **Token burn.** The build hit repeated usage-limit pauses. Probable cause: every `claude -p` call carried the harness context (`out/token_probe.json`): 84,976 to 98,421 input tokens for a tiny haiku prompt, about 98,400 for sonnet. After a strict-config flag set and a clean working directory (99ffc73), about 650 and 629. Notional costs above include that overhead.
- Not attempted: whole-product coverage, image embeddings, multi-tenant serving, a UI, the mysql and postgres drivers.

## 12. Another week

1. **Answer synthesis that cites what it retrieves**, measured against the gold claims with retrieval held fixed. Retrieval finds the gold source (recall 0.917) and the answer cites 0.302 of it, so the score is lost here.
2. **A second calibrated judge on real answers, repeated runs and a clean R1 reference.** One judge and a one-sample noise bound leave every ablation delta unreadable.
3. **Wider brain coverage and new unseen bugs for the triager.** In 7 of 8 held-out reports the brain held no relevant fact, so the triager cannot be judged yet.

## 13. What I do not defend

- **A single judge.** Haiku alone votes on real claims, validated only on a 40-pair synthetic set. Judges disagree (claim kappa 0.297, answer kappa 0.108 under v2).
- **Absolute accuracy.** 0.24 depends on one strict judge and an unaudited pre-check. Only differences under one method mean anything.
- **The dev fixes.** None was statistically supported, and anchored retrieval failed its gate.
- **The held-out triage set.** Seen once, weak labels, and v3 does not beat the majority baseline.
- **The noise floor** is one extra sample for two conditions, and no clean R1 reference exists.
- **Token columns on older runs** read 69k to 206k per answer against about 25k, unexplained.
- **The memory ablation.** Learned facts are not held out from the questions scored.
- **Small n.** 67 questions, 28 in test, about 4 per kind.
- **The canon spot check** (15 of 15), graded by me, and **the leak check**, which missed the reader target.
- **Shared model family.** Extractor and answer model are one family, so a shared bias would not show.
