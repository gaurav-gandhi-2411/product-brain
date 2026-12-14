# Design: a release-aware brain for one slice of Memos

I built a knowledge layer for a web product. It reads the docs, the running app, the code, the tests and the issue tracker, keeps what it learned in one SQLite file, and answers questions with evidence and a release number. The product is [Memos](https://github.com/usememos/memos). The slice is memo visibility and sharing. Every number below is measured unless it says otherwise, and points at the artifact that holds it.

## 1. The release pair and the slice

I picked Memos 0.30.0 (R1, released 2026-07-26) and 0.31.0 (R2, released 2026-09-19). There are no 0.31.x patch releases; the next tags are 26.10-rc.1, 26.10.0 and 26.11.x, so R2 bugs are fixed in the 26.x line (see section 9).

R2 adds spaces, so who can read a memo depends on space membership as well as PRIVATE, PROTECTED and PUBLIC. It also drops the RSS feed, stores the access mode as a setting instead of deriving it from `MEMOS_INSTANCE_URL`, and moves `server/router/api/v1/` to `server/api/v1/`. The pairs 0.31.0 to 26.10.0 and 26.10.0 to 26.11.0 are mostly editor work and a router swap. Four gates for the pick all passed (`docs/decisions.md` D1).

## 2. Sources and ingest

Five source types feed the brain. Ingest is plain code with no model.

| Type | What goes in | R1 count | Artifact |
|---|---|---|---|
| doc | 23 pages split on headings | 97 sections | `docs/ingest_r1.md` |
| code | 46 files, Go chunked by symbol | 382 chunks | `docs/ingest_r1.md` |
| test | one per `Test...` function, 9 files | 47 | `docs/ingest_r1.md` |
| issue, pr | keyword and rank selection from the tracker | 145 issues, 105 PRs | `docs/ingest_r1.md` |
| ui | Playwright crawl of the slice as admin, user and guest, in public and private mode | 244 observations | `docs/live_r1.md`, D4 |

R1 ends at 1,106 sources with the crawl observations and screenshots (D7). R2 has 1,385 (`docs/ingest_r2.md`): 505 unchanged from R1 and copied by identity, 880 fresh, 292 changed and 588 added (`docs/delta_r1_r2.md`, `out/delta_R1_R2.json`). The other 61 R1 sources are gone.

The build-time crawl is type `ui`; `live` is reserved for what an investigation does at query time (D4). The code ingester follows renames (D2, D7), or the delta would count 18 renamed files as 18 deletions and 18 additions.

Cut at ingest: the mysql and postgres drivers, most of `web/src` (11 hand-picked files), any issue outside a ranked top 70 for extraction, and issue comment threads.

## 3. The model of knowledge

```mermaid
erDiagram
    node ||--o{ fact_evidence : "source_id"
    fact ||--o{ fact_evidence : "fact_id"
    fact ||--o{ conflict : "fact_a, fact_b"
    node ||--o{ source_version : "node_id"
    node ||--o{ text_fts : "source_id"
    node {
        text id PK
        text type
        text name
        text attrs
    }
    fact {
        int id PK
        text subj
        text pred
        text obj
        real confidence
        text valid_from
        text valid_to
        text status
        text created_by
    }
    fact_evidence {
        int fact_id
        text source_id
        text span
    }
    probe {
        int id PK
        text question_sig
        text release
        text sources_checked
        text result
        text at
    }
    conflict {
        int fact_a
        int fact_b
        text rule_applied
        int winner
        text note
        text release
    }
    text_fts {
        text source_id
        text release
        text kind
        text title
        text text
    }
    source_version {
        text source_key
        text release
        text node_id
        text content_hash
    }
    update_log {
        text release
        text key
        int n
    }
```

A `fact` is a (subject, predicate, object) triple with a confidence, a validity range and a status. A fact without a verbatim evidence span is dropped at ingest, so every statement traces to a source id and a quote. `probe` records absence: "I looked for a password option on share links and found none" is a `not_found` probe, "I never looked" is no row. `source_version` gives each source a release-free key and a content hash, so the delta engine can say "unchanged" (D7).

Confidence comes from source type: live and crawl observations 0.95, tests 0.90, code 0.85, docs 0.70, issues 0.50, plus 0.05 per extra agreeing source type, capped at 0.99 (D4). The belief order is live, ui, test, code, docs, issue, since the docs are a claim about the running app. `fact.valid_to` is the last release the fact holds, so a fact retired at R1 still answers R1 questions (D8).

## 4. Extraction and canonicalisation

Haiku extracts facts in batched calls, strict JSON out. A `claude -p` call costs about 9 to 11 seconds before it does anything, so I do not call it per fact (D3). At R1 the first extract returned 402 facts from 488 chunks in 62 batches. Thirteen failed validation, all `span_not_verbatim` (3.2%). The other 389 merged into 276 distinct triples. With 126 crawl facts, from 55 deterministic rules over the crawl's status codes, the db held 406 facts (`docs/facts_r1.md`, 62 calls, 6,274,518 tokens in, 209,422 out, 478.8 s, 2.758 USD notional on the subscription).

Canonicalisation uses a closed vocabulary of 55 entities with aliases, exact duplicate merging, then a haiku pass over (subject, predicate) groups that returns equivalence classes. Guards reject rather than repair: polarity words and number sets must match inside a class (`docs/canon_r1.md`). 406 facts became 357 at R1 (352 after canon, plus 5 doc-versus-app pairs from the conflict step). The model merged 15 classes and absorbed 20 facts, after 11 exact duplicates. I spot-checked 15 of the 26 merged facts, with `random.Random(42)`. All 15 were correct, but the sample is small and an earlier one had a wrong merge: a canonical phrase dropped the condition "when share_token is sent". The guards check polarity and numbers, not qualifiers.

Facts with evidence from at least two source types, counting only evidence that exists at that release, with issues and PRs as one type (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/rebuild_R2_stats.json`):

| Build | Facts valid | >= 2 source types | >= 3 source types |
|---|---|---|---|
| R1 | 357 | 35 | 10 |
| R2, incremental update | 617 | 34 | 10 |
| R2, full rebuild | 544 | 32 | 11 |

A fact counts if it is valid at the release. Its source types are the distinct types of evidence whose source exists at that release, which includes issues and PRs from an earlier release not fetched again. Live observations and corrections count as one live type (`asof.types_at` in `brain/asof.py`).

My target was 15 facts with three or more source types. I missed it (10 at both releases, 11 in the full rebuild) and did not force merges. A fact in a doc and in the code is usually phrased differently, and the closed vocabulary does not cover the keyed audience objects (`guest: yes`, `admin: yes`) behind most visibility claims.

## 5. Conflicts: where the docs disagree with the app

Six doc-versus-app conflicts at R1 and two at R2.

R1 (`docs/facts_r1.md`):

1. Three docs pages (`faq.mdx`, `usage/sharing.mdx`, `configuration/security.mdx`) say you can disable PUBLIC visibility in instance settings. The admin settings pages and the code have no such control.
2. `getting-started.mdx` says registration stays disabled. A fresh instance accepts anonymous sign-up (200).
3. `usage/sharing.mdx` says share links sign attachment URLs. The share page asks for the file without a `share_token` and gets 401.
4. `usage/sharing.mdx` says a PRIVATE memo is readable only by its owner. An admin gets 403 directly, but can mint a share link and read it that way.
5. The docs say the share dialog has an "Open image" button. The UI has "Share as image".
6. Detected: the crawl says an admin cannot read a private memo (403), a code chunk says an admin can. The crawl wins by rule. I think both are true, since the code line is about attachments.

R2 (`docs/update_r2.md`):

1. `usage/sharing.mdx#safe-sharing-habits` still says to disable public memos in Instance Settings. The app has no such control at R2 either. Winner: ui.
2. `admin/users-roles.mdx` says instance administration does not grant access to private content. The crawl shows an admin reading a private memo with 200. Winner: ui. The R2 CHANGELOG says admins can now read private memos, so the docs contradict themselves too (docs against docs is skipped by design).

The first conflict pass at R1 reported 41 rows, 35 of them free-text paraphrases of `expires_after` and `instance_mode_determined_by`. I set `compare: false` on the four free-text predicates, which dropped the false positives and also true ones I cannot detect now. The belief order for intended behaviour (docs and maintainer statements) never fires, for the same reason.

One conflict is not stored: a fresh R2 container started with `MEMOS_INSTANCE_URL` set came up PUBLIC, although the R2 docs say that variable no longer changes access. No R2 `ui` observation of it is stored.

## 6. Keeping up: R1 to R2

An update must be cheaper than a rebuild, so I re-extract only changed and added sources (D8). The delta (`docs/delta_r1_r2.md`):

| Kind | Unchanged | Changed | Added | Removed |
|---|---|---|---|---|
| doc sections | 52 | 40 | 158 | 5 |
| code symbols | 212 | 128 | 313 | 51 |
| tests | 35 | 7 | 53 | 5 |
| ui observations | 195 | 49 | 10 | 0 |
| screenshots | 11 | 66 | 0 | 0 |
| issues | 0 | 0 | 16 | 0 |
| pull requests | 0 | 2 | 38 | 0 |
| total | 505 | 292 | 588 | 61 |

The rules, in order. An R1 fact whose source has an unchanged R2 twin gets an evidence row on the twin and stays valid. Changed and added sources go through the same extraction as R1. A triple equal to a fact valid at R2 extends it; any other is new, with `valid_from=R2`. An R1 fact left with no evidence at R2 is a retirement candidate; canon runs first, so one that merges with a new fact is rescued. The rest get `valid_to=R1` and `status=retired`.

Counts (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/update_R2_cold.json`): 357 facts valid at R1 and 617 at R2, of which 252 are carried over and 365 are new. There were 111 retirement candidates, 6 rescued by canon and 105 retired, 31 of them with a replacement on the same subject and predicate. An admin reading a private memo is retired at R1 (facts 274, 275) and current at R2 (113, 779). The RSS fact (30) is retired at R1, and fact 398 says RSS is gone at R2 (PR #6243).

Incremental update against a full rebuild at R2, each run once, the rebuild on a copy of the db with an empty LLM cache (`out/rebuild_R2_stats.json`):

| | Incremental | Full rebuild | Saving |
|---|---|---|---|
| LLM calls | 86 | 107 | 19.6% |
| Wall seconds | 698.5 | 837.0 | 16.5% |
| Cost, notional USD | 4.005 | 4.543 | 11.8% |

The saving is modest. About 70% of the R2 sources are new or changed, and a batch costs about 100k input tokens of fixed CLI context whether it is full or not, so sending 496 of 716 chunks does not cut the bill by 31%. With 5% of the product changed the incremental path would win by far more.

The staleness guard (`tests/test_staleness.py`, on a fixture and a copy of the real db) checks that no current fact lacks evidence at its latest release, that as-of queries filter correctly in both directions, and that every retired fact has `valid_to=R1` and an R1 evidence row. Violations on the real db: 0, 0 and 0.

By exact normalised triple, 212 of 617 incremental facts are in the full db (0.344) and 212 of 544 full facts are in the incremental db (0.390) (`out/compare_R2.json`). That says more about the extractor than the update, since two haiku runs phrase most facts differently. **I did not measure semantic agreement**, so I cannot claim the incremental db matches the full rebuild. Confidence is also recomputed from evidence at the newest release, so R1 queries see the R2 value for facts that live on (TODO in D8).

## 7. The agent

One retrieval agent owns routing and sufficiency.

```mermaid
flowchart TD
    Q[question] --> PRE[deterministic pre-classifier<br/>time scope, live cue, conflict cue, roles]
    PRE --> PLAN[planner and sufficiency check<br/>sonnet, sees question, hits, own trace]
    PLAN -->|enough| VAL
    PLAN -->|routes| ROUTES
    subgraph ROUTES[routes, up to 3 rounds]
        G[graph<br/>facts and probes]
        T[text<br/>FTS over sources]
        I[image<br/>crawl screenshots and routes]
        C[code_rg<br/>rg over the slice at the tag]
        L[live<br/>Playwright investigator]
    end
    ROUTES --> PLAN
    PLAN -->|3 rounds used| VAL
    VAL[validator<br/>ids exist, release matches, every claim cited,<br/>else rewritten to unknown]
    VAL --> ANS[answer, unknown with missing items, or conflict note]
```

The pre-classifier is plain code. The planner is Sonnet and decides routes and sufficiency in one call, for at most three rounds. The live route runs last in a round so it can use endpoint strings from retrieved code, docs and tests. An unsupported sentence becomes "unknown" with a list of what is missing. The prompts forbid prior knowledge of the product. I cannot prove the model uses none, but the scorer checks that cited ids exist and match the release.

### The live investigator

For "what happens if" questions that stored evidence cannot answer, the agent calls an investigator (`docs/live_investigator.md`). It acts on a fresh Memos container with only the users seeded: one Sonnet call per step, strict JSON, at most 8 steps, through Playwright. Tool and actor allow-lists and an origin guard that aborts any request outside the sandbox live in code. Page text goes through `brain.redact.mask` first. A semaphore caps live sandboxes at 3. It never writes `brain.db`; a caller that wants observations kept calls `persist`.

Two real runs, no cache hits (`docs/live_investigator.md`):

| Run | Steps | Container start | Seed | Per model step | Total |
|---|---|---|---|---|---|
| R1 pub, private memo read by bob and guest | 4 | 1.08 s | 0.67 s | 10.3 to 12.3 s | 46.6 s |
| R2 priv, public memo, guest, flip access | 8 | 1.06 s | 0.68 s | 10.1 to 19.2 s | 104.3 s |

Smoke a (R1) gave the expected answer: bob 403, guest 401 on a private memo. Smoke b (R2) was an honest partial: it found no field to flip access with, and said so. My hint was partly wrong (the GENERAL setting). The investigator cannot click, type, or wait for an element, so a UI-only flow is out of reach.

### Two real wrong first routes

From dev-split traces, `out/traces/dev_base_r1/` (gitignored; `out/eval/dev_base_r1/det_scores.json`).

**q-028, "The 0.30 docs say I can disable the PUBLIC visibility option in instance settings. Where exactly is that setting?"** The code route guessed an identifier (`disallowPublicVisibility`) and got 0 hits. The graph route (24 hits, including issue #3041) and image route (6) carried the gold answer ("no such setting in 0.30, three docs pages say there is one"), in 3 calls and 39.2 s. The empty search wrote no `not_found` probe (`absent_probe` is 0.0 in the baseline).

**q-034, "Can I protect a 0.30 share link with a password?"** Gold behaviour is unknown. Round 1 ran four routes and got 23, 9, 10 and 16 hits. The code route returned `MemoService` rows from the proto at `81c54b0`, not the `MemoShare` message, which reached the pack only in round 3. The answer matched the gold status, in 4 calls and 50.09 s. The code route returned ten hits every time, so a hit count says nothing about whether they help. Looking up a symbol the slice map knows before running `rg` would fix it; I did not build it.

## 8. Consumers: routing, test author and triager

Both consumers use the brain only and never see the repos. The shared packer has hard token budgets: 3,000 tokens for the test author, 1,500 per report for the triager. The agent uses it too; the q-034 dev trace shows 85 items kept at 6,000 tokens, two issues dropped, one truncated. `brain testgen` writes a Playwright pytest file for a feature, runs it against R2, and gets one repair round.

**Routing in use** (dev split, 20 R2 and 19 R1 questions; `docs/diagnosis.md`, `out/diagnosis_dev.json`). In full@R2 the planner made 28 graph, 90 text, 2 image, 60 code_rg and 28 live calls. The agent gets one live investigation per question, so 17 of the 28 live calls in full@R2 and 12 of 20 in full@R1 were refused. Live ran on 11 of 12 `needs_live` questions against 8 of 27 others, and on every question with a pre-classifier live hint (7 of 7 at R2, 5 of 5 at R1).
**The triager** (`brain triage`) labels a bug report duplicate, regression (cites an R1 fact and the R2 change) or expected. v1 packs brain context and labels in one call. v2 reserves 40 percent of the budget for doc facts and sections, adds a sufficiency test, and reproduces gated bugs live on R1 then R2. In v3 (`brain triage --v3`) the model only maps the report to a claim (subject, predicate, expected, reported, one endpoint), and a fixed rule labels it: regression (an R1 retired fact plus its R2 successor, else a live pair), expected, duplicate, else bug_not_regression. I fixed the thresholds before the held-out run. Its first pass on the 21 dev bugs scored 2/21, over-firing regression 9 times and expected 5 on generic words. I tightened the thresholds (MIN_TOPIC 3, MIN_DUP_TOPIC 4, SIDE_MIN 2) and reached 10/21, tuned on seen bugs. On the held-out 8, run once, v3 scored 3/8, the majority baseline. No rule fired, so every label was the default (regression recall 0/2, expected 0/3). So v3 does not beat a constant guess; its rules are strict enough not to invent labels, at the price of defaulting. The brain has no R1 behaviour fact or intent text for most of these reports, and live endpoint templates conflate resources (bug-13: a memo and its comment share `{id}`).

## 9. Evaluation

### The question set

Sixty-seven questions in seven kinds, frozen before any tuning: live 20, adversarial 9, conflict 9, change 8, behaviour 7, procedure 7 and unknown 7 (`eval/questions.yaml`). `eval/FROZEN` holds the sha256 `ab3529b89b13840b26add7b7dae17af28247ef4af7430668be7c294394452781`. The split is `eval/split.yaml`, 39 dev and 28 test, `random.Random(42)`, stratified by kind. I tune on dev outputs only and read no test output until the final run.

My first set was written by an executor that could read `brain.db`, so gold answers could echo the brain. I threw it away (sha256 `9a42241e...71e7`, `eval/archive/`). A separate executor that saw only the upstream repos, GitHub and running containers wrote the second.

### The leak check, and where it missed

A separate verifier checked the 20 live-kind questions against `brain.db` read-only (`eval/leak_check.yaml`). The first draft failed: the R1 crawl had scripted the share lifecycle, so four of five R1-only live questions were answerable from stored rows. The author revised twice, then I froze it. On the 12 R1-side live questions I use two readings: "reader" (could a competent reader answer from stored rows) and "strict" (is every claim literally in a retrieved row). Not answerable scores 1, partial 0.5, answerable 0, target 7 of 12. Reader: 2 not, 6 partial, 4 answerable, tally 5.0, missed. Strict: 3, 8 and 1, tally 7.0, met. The 8 R2-only live questions score 0.5 (reader) and 3.5 (strict). By the harsher reading I missed my own target. I stopped revising rather than shape the questions to the brain I had.

### The triage sets

The first dev set had 13 bugs and one regression, so "never say regression" scored 12 of 13. I rebuilt it (`eval/bugs.json`, sha256 `c1ac51e8e170a728dfbf04191a74a1673cb4ff99a47d8958fc0615e58d598de6`): 21 real reports, 11 `bug_not_regression`, 4 `expected`, 3 `duplicate`, 3 `regression`. The majority class is 11 of 21, 52%. I reproduced the three regressions on running containers (`eval/bug_repro/`): #6419, #6399 and #6603. **None is in the visibility slice.** I searched for in-slice ones (237 commits by title, 135 merged PR bodies, about 30 issue keywords, the 26.10.0 to 26.11.3 release notes); those I found were already broken at R1. With no 0.31.x, "regression" means against R1 facts. Per `eval/bugs.README.md`, two duplicates are off-slice and two `expected` labels rest on soft evidence.

v2 and v3 were designed after I saw v1 on these 21, so I collected a held-out set once the design was fixed (`eval/bugs_holdout.json`, sha256 in `eval/FROZEN_BUGS_HOLDOUT`, frozen before any run): 8 reports, 2 regression, 3 expected, 3 bug_not_regression, 0 duplicate, 4 in the slice. It is weak. #6316 was fixed inside one release candidate and reported against main, and #6119 is a regression against v0.29.1, not R1. No item ran live (`eval/bugs_holdout.README.md`).

### Scoring: claim level (v2)

v1 graded whole answers with two judges (kappa 0.314 over 175 answers, `out/results.md`). After the M6 runs I replaced it, so every number in section 10 is v2.

- **Gold claims.** Each gold answer is split into atomic claims (`eval/gold_claims.yaml`), written from the gold answers alone, blind to system answers (commit a941506), then frozen (`eval/FROZEN_CLAIMS`, sha256 `9bd0e87c0bb0...`). `brain rescore` refuses to run on a mismatch.
- **Judges.** haiku and local qwen2.5:7b each say yes or no per claim, seeing the question, one claim and the answer text, never the other judge, the config or the gold answer. Claim consensus: both yes 1, both no 0, split 0.5. An answer is correct at 0.7 or more, fixed before I saw results.- **Tests.** CIs are bootstrap, 2,000 resamples of questions, seed 42. Ablations use exact two-sided McNemar.
- **Deterministic checks**, separate from the judges (`brain/claims.py`, answer text only, not tuned on system answers): `unknown_stated`, `missing_named`, `both_values`, `conflict_flagged`, `release_stated`, `locators_valid`.
- **Agreement.** Claim kappa is 0.297 (raw 0.643, 999 pairs); answer kappa at the 0.7 bar is 0.108 (raw 0.649, 242 pairs); v1 was 0.314. Claim splitting did not help agreement: haiku marked 202 of 999 claims present, qwen 513.

## 10. Results

Source: `out/final/results_final.md` and `.json` (`brain rescore`), runs `out/eval/fin_*`, one per config, code sha 1d419f3 (learn pass 80df912). **The metric changed from v1, so v1 and v2 numbers are not comparable.** Binary accuracy is near floor because haiku is strict, so read the mean claim fraction. Brackets are 95% CIs. The test split is the headline.

| Config | n | Binary, test | Claim fraction, test |
|---|---|---|---|
| **full R1+R2** | 28 | 0.18 [0.04, 0.32] | 0.37 [0.27, 0.47] |
| full@R2 | 16 | 0.31 [0.12, 0.56] | 0.45 [0.31, 0.59] |
| full@R1 | 12 | 0.00 [0.00, 0.00] | 0.26 [0.15, 0.38] |
| learn-pass@R2 | 16 | 0.12 [0.00, 0.31] | 0.40 [0.30, 0.49] |

On test the three ablations score 0.42 to 0.46 claim fraction against 0.45 for full@R2. On all 67 questions, full R1+R2 is 0.19 [0.10, 0.28] binary and 0.40 [0.33, 0.46] claim fraction. R2 runs cover the 36 questions that touch R2, R1 runs the other 31. The learn pass ran with `--learn` on; the later runs used the learned db, so only no-memory hides the learned facts. Claim fraction by kind, full R1+R2: adversarial 0.64 (n=9), unknown 0.63 (7), conflict 0.48 (9), behaviour 0.47 (7), change 0.30 (8), procedure 0.29 (7), live 0.22 (20). Deterministic checks: `locators_valid` 67/67, `release_stated` 58/67, `conflict_flagged` 8/9, `both_values` 6/8, `missing_named` 4/7, `unknown_stated` 3/7.

### Ablations against full@R2 (all 36 questions)

| Config | Claim fraction (diff) | Binary diff | Lost / won | McNemar p | Calls / q | Tokens in / q |
|---|---|---|---|---|---|---|
| full@R2 | 0.42 | | | | 3.61 | 108,385 |
| no-memory@R2 | 0.37 (-0.05) | -0.06 | 3 / 1 | 0.625 | 3.69 | 109,115 |
| no-graph@R2 | 0.36 (-0.06) | -0.08 | 3 / 0 | 0.250 | 3.83 | 26,509 |
| no-live@R2 | 0.36 (-0.06) | -0.03 | 2 / 1 | 1.000 | 3.75 | 26,080 |
| learn-pass@R2 | 0.35 (-0.07) | -0.11 | 5 / 1 | 0.219 | 3.72 | 206,419 |

Claim-fraction diffs are differences of rounded means. I computed no paired interval, and the per-config intervals overlap. Tokens in follow cached replays, not the config (`docs/diagnosis.md`), and 26 of the 36 full@R2 rows were resumed from an interrupted pass (`out/fin_full_r2.log`), so do not compare tokens or wall.

**No ablation shows a detectable effect.** Every p is above 0.2, on at most 6 discordant questions. All four point slightly down; I do not read that as a benefit of any part. Why, from the dev diagnosis (`docs/diagnosis.md`):

- **Graph.** Paired on 20 dev questions, full minus no-graph is +0.034 claim fraction, and calls, retrievals and packed tokens are within noise. Without the graph the planner asks live more (46 live calls against 28).
- **Live.** It does not limit the score. All 11 failing `needs_live` dev questions made a live call, with one investigation each. Only the 10 live questions at R2 move: 0.29 with live, 0.14 without (n=10, untested).
- **Memory.** The learn pass wrote 299 live facts (181 at R2, 118 at R1) from 192 `live_observation` sources. no-memory against full is 0.37 against 0.42, p 0.625. The facts came from live runs on these same questions, so a gain would be partly self-fed, and none shows. no-graph and no-live share the learned db, so memory confounds them.
- **Where the points go.** 36 of 39 dev answers fall under 0.7. By hand, one reader: retrieval_miss 11, other 14 (incomplete 10), over_unknown 5, missed_conflict 3, judge_error 3, wrong_release 0. The limit is evidence the agent cannot reach and answers that drop claims, not the parts I ablated.

### Triage

Source: `out/triage3_report.md`. On the 21 seen bugs: v1 11/21 = 52.4%, v2 10/21 = 47.6%, v3 10/21 = 47.6%, majority baseline (always `bug_not_regression`) 11/21 = 52.4%. Held-out 8, v3 only: 3/8 = 37.5%, baseline 3/8.

Recall on the 21 (v1 / v2 / v3): regression 0.00 / 0.00 / 0.00 (3 bugs), expected 0.00 / 0.00 / 0.00 (4), duplicate 0.33 / 0.33 / 0.00 (3), bug_not_regression 0.91 / 0.82 / 0.91 (11); precision of bug_not_regression 0.62 / 0.69 / 0.56. Why v1 failed (`docs/triage_diagnosis.md`): issue and PR rows took 38 to 88 percent of the 1,500-token budget. The brain holds no R1 behaviour fact for the three regressions, and no intent text for bug-10 and bug-18. The triager's value is not demonstrated.

### Live findings, a correction, test generation

Source: `out/m5_demo.md`, `out/m5_retriage.json`, `out/tests/RUN.md`. The v2 triage run wrote 106 facts with `created_by='live'`: 39 retired at R1, 24 open from R1, 43 from R2. Rerunning bug-19 and bug-20 skipped the live look and kept the labels: 8 calls and 26.0 s became 1 call and 3.6 s, and 11 calls and 62.9 s became 1 call and 0.2 s (a cache hit). Two bugs is a demonstration. `brain correct` on q-006: I rewrote fact 140 from the gold answer, with no maintainer check, and the answer moved toward gold but is still not right. Test generation, one feature (a share link on a memo, against R2): the test passed on attempt 1 in 6.1 s. One feature says nothing about a pass rate.

### Appendix: v1 results (superseded, different metric)

`out/results.md`: the same 67 questions and judges, graded on whole answers, kappa 0.314 over 175 answers. Accuracy: full@R2 0.51, no-graph 0.53, no-live 0.50, no-memory 0.50, full@R1 0.45, full R1+R2 0.48, test split 0.52; 35 of the 67 combined answers were disputed. At v1 no-memory could not matter, since `brain.db` held no live facts. On the R1 dev baseline (`out/eval/dev_base_r1/det_scores.json`) `recall_cited` was 0.302 against `recall_retrieved` 0.917: the agent often retrieves the gold source and does not cite it.

## 11. Scope: what I cut

- **Procedure replay.** The replayer that runs a saved procedure with no planning call is not built, so the seven `procedure` questions test what the agent knows, not what it saved.
- **Three repeats cut to one.** Every difference is single-run, and I never measured a rerun noise floor.
- **Agent fixes, all reverted.** I tried three changes on dev only (`docs/worklog_mon.md` step 3; baseline mean claim fraction 0.370 over 39 questions). A live budget (tell the planner whether a live run is left, allow a second built from `missing`) cut refused live calls from 0.74 per answer to 0, but the claim fraction fell to 0.345 (R2: 3 questions up, 9 down), so I reverted it (ff021f5). Image search in round 1 gave 0.318 (reverted, 10d49c9), listing sub-questions first 0.334 (reverted, 53e452c). Swings on unrelated questions were as large as the effects. No fix ran on test.
- **Memory, `brain ask --learn`.** Built and kept (0699d42). After a live investigation it stores the observations as `live_observation` sources and the findings as facts with `created_by=live`. A fact seen at both releases runs from R1; one seen at a single release is stored for that release. It refuses `data/brain_public.db`, and `--no-memory` hides learned facts. Measured effect: none detectable.
- **Usage-limit pauses and token burn.** The build hit four five-hour usage-limit pauses and then a weekly limit. Probable cause: every `claude -p` call carried the harness context. `scripts/token_probe.py` sent three identical tiny prompts per model (`out/token_probe.json`). Before: haiku 84,976, 84,978 and 98,421 input tokens, sonnet 98,398 to 98,402. After `--strict-mcp-config --setting-sources "" --disable-slash-commands` and a clean working directory (99ffc73): haiku 648 to 651, sonnet 629 each time. The notional costs above (2.758, 4.005, 4.543 USD) and the `docs/update_r2.md` token counts include the overhead, so token columns mix runs from before and after the fix. The incremental against full ratios are unaffected.
- Not attempted: whole-product coverage, image embeddings, multi-tenant serving, a UI, the mysql and postgres drivers.

## 12. Another week

1. **Measure noise first.** Three runs per config, two per judge. At one run, 0.03 is noise.
2. **Test agent fixes on a held-out split**: a second live investigation, and a symbol-aware code route that writes `not_found` probes (q-034, q-028).
3. **Semantic agreement between update and rebuild**, from a hand-labelled sample of 100 facts. Exact-triple agreement of 0.34 and 0.39 is uninterpretable.
4. **Hand labels on disputed answers**, then recalibrate the judges.
5. **Triager.** Intent text for the bugs that have none, and a held-out set with duplicates and clean regressions.
6. **A procedure replayer, then an investigator that can click.**

## 13. What I do not defend

- The 15-of-15 canon spot check, which I graded myself.
- 67 questions, 28 in test, about 4 per kind: a one-question difference looks like an effect, and test CIs are up to 0.44 wide.
- No held-out set for agent fixes beyond dev, and I read dev outputs to choose them.
- The judges disagree: claim kappa 0.297, answer kappa 0.108, and qwen marks 311 more claims present than haiku.
- The leak check, which missed the reader target.
- The triager: no version beats the majority baseline, and the held-out 8 has weak regression labels, no duplicate and no live repros.
- The memory ablation: the learn pass ran on the questions later scored, so learned facts are not held out, and no-graph and no-live share the learned db.
- One run per config, no variance estimate.
- Cross-source agreement: only 34 of 617 R2 facts have two or more source types.
- The extractor and answer model are the same family, so a shared bias would not show as a disagreement.
