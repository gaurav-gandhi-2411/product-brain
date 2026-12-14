# Design: a release-aware brain for one slice of Memos

I built a knowledge layer for a web product. It reads the docs, the running app, the code, the tests and the issue tracker, keeps what it learned in one SQLite file, and answers questions with evidence and a release number. The product is [Memos](https://github.com/usememos/memos). The slice is memo visibility and sharing. Every number below is measured unless it says otherwise, and points at the artifact that holds it.

## 1. The release pair and the slice

I picked Memos 0.30.0 (R1, released 2026-07-26) and 0.31.0 (R2, released 2026-09-19). There are no 0.31.x patch releases. The next tags are 26.10-rc.1, 26.10.0 and 26.11.x, so bugs in R2 are fixed in the 26.x line. That matters for the triage set in section 9.

The visibility model changes in this window. R2 adds spaces, so who can read a memo now depends on space membership as well as PRIVATE, PROTECTED and PUBLIC. R2 also drops the RSS feed, stores the access mode as a setting instead of deriving it from `MEMOS_INSTANCE_URL`, and moves `server/router/api/v1/` to `server/api/v1/`. The pairs 0.31.0 to 26.10.0 and 26.10.0 to 26.11.0 are mostly editor work and a router swap. Four gates for the pick all passed (`docs/decisions.md` D1).

## 2. Sources and ingest

Five source types feed the brain. Ingest is plain code with no model.

| Type | What goes in | R1 count | Artifact |
|---|---|---|---|
| doc | 23 pages split on headings | 97 sections | `docs/ingest_r1.md` |
| code | 46 files, Go chunked by symbol | 382 chunks | `docs/ingest_r1.md` |
| test | one per `Test...` function, 9 files | 47 | `docs/ingest_r1.md` |
| issue, pr | keyword and rank selection from the tracker | 145 issues, 105 PRs | `docs/ingest_r1.md` |
| ui | Playwright crawl of the slice as admin, user and guest, in public and private mode | 244 observations | `docs/live_r1.md`, D4 |

R1 ends at 1,106 sources once the crawl observations and screenshots are counted (1,106 `source_version` rows, D7). R2 has 1,385 sources (`docs/ingest_r2.md`): 505 unchanged from R1 and copied by identity, and 880 fresh, 292 changed and 588 added (`docs/delta_r1_r2.md`, `out/delta_R1_R2.json`). The other 61 R1 sources are gone at R2.

The build-time crawl is evidence of type `ui`; `live` is reserved for what an investigation does at query time (D4). The code ingester follows renames (D2, D7), or the delta would call 18 renamed files 18 deletions and 18 additions.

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

A `fact` is a (subject, predicate, object) triple with a confidence, a validity range and a status. A fact without a verbatim evidence span is dropped at ingest, so every statement traces to a source id and a quote. `probe` records absence: "I looked for a password option on share links and did not find one" is a probe with result `not_found`, while "I never looked" is no probe row. `source_version` gives each source a release-free key and a content hash, so the delta engine can say "unchanged" (D7).

Confidence comes from source type. Live and crawl observations start at 0.95, tests at 0.90, code at 0.85, docs at 0.70, issues at 0.50, plus 0.05 for each extra agreeing source type, capped at 0.99 (D4). The belief order is live, ui, test, code, docs, issue: the docs are a claim about the running app. Validity is by release. `fact.valid_to` is the last release the fact holds, so a fact retired at R1 still answers R1 questions (D8).
## 4. Extraction and canonicalisation

Haiku extracts facts in batched calls, strict JSON out. A `claude -p` call costs about 9 to 11 seconds before it does anything, so I do not call it per fact (D3). At R1 the first extract returned 402 facts from 488 chunks in 62 batches. Thirteen failed validation, all `span_not_verbatim` (3.2%). The remaining 389 merged into 276 distinct triples. Add 126 crawl facts, from 55 deterministic rules over the crawl's status codes, and the old db held 406 facts (`docs/facts_r1.md`, 62 calls, 6,274,518 tokens in, 209,422 out, 478.8 s, 2.758 USD notional on the subscription).

Canonicalisation uses a closed vocabulary of 55 entities with aliases, exact duplicate merging, then a haiku pass over (subject, predicate) groups that returns equivalence classes. Guards reject rather than repair: polarity words and number sets must match inside a class (`docs/canon_r1.md`). 406 facts became 357 at R1 (352 after canon, plus 5 doc-versus-app pairs from the conflict step). The model merged 15 classes and absorbed 20 facts, with 11 exact duplicates merged before it. I spot-checked 15 of the 26 merged facts, with `random.Random(42)`. All 15 were correct, but it is a small sample, and an earlier sample had one wrong merge: a canonical phrase dropped the condition "when share_token is sent". The guards check polarity and numbers, not qualifiers, and I did not tighten the prompt.

Facts with evidence from at least two source types, counting only evidence that exists at that release, with issues and PRs as one type (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/rebuild_R2_stats.json`):

| Build | Facts valid | >= 2 source types | >= 3 source types |
|---|---|---|---|
| R1 | 357 | 35 | 10 |
| R2, incremental update | 617 | 34 | 10 |
| R2, full rebuild | 544 | 32 | 11 |

A fact counts if it is valid at the release (`valid_from` at or before it, `valid_to` empty or at or after it). Its source types are the distinct types of evidence whose source exists at that release: the source carries that release, or it is an issue or PR from an earlier release that was not fetched again. Live observations and corrections count as one live type (`asof.types_at` in `brain/asof.py`).

My target was 15 facts with three or more source types. I missed it (10 at both releases, 11 in the full rebuild) and did not force merges. A fact in a doc and in the code is usually phrased differently, and the closed vocabulary does not cover the keyed audience objects (`guest: yes`, `admin: yes`) behind most visibility claims. I have no release-filtered single-type share, so I report none.

## 5. Conflicts: where the docs disagree with the app

Six doc-versus-app conflicts at R1 and two at R2.

R1 (`docs/facts_r1.md`):

1. Three docs pages (`faq.mdx`, `usage/sharing.mdx`, `configuration/security.mdx`) say you can disable PUBLIC visibility in instance settings. The admin settings pages and the code have no such control.
2. `getting-started.mdx` says registration stays disabled. A fresh instance accepts anonymous sign-up (200).
3. `usage/sharing.mdx` says share links sign attachment URLs. The share page asks for the file without a `share_token` and gets 401.
4. `usage/sharing.mdx` says a PRIVATE memo is readable only by its owner. An admin gets 403 reading it directly, but can mint a share link and read it that way.
5. The docs say the share dialog has an "Open image" button. The UI has "Share as image".
6. Detected: the crawl says an admin cannot read a private memo (403), a code chunk says an admin can. The crawl wins by rule. I think both are true, since the code line is about attachments.

R2 (`docs/update_r2.md`):

1. `usage/sharing.mdx#safe-sharing-habits` still says to disable public memos in Instance Settings. The app has no such control at R2 either. Winner: ui.
2. `admin/users-roles.mdx` says instance administration does not grant access to private content. The crawl shows an admin reading a private memo with 200. Winner: ui. The R2 CHANGELOG says admins can now read private memos, so the docs contradict themselves too (docs against docs is skipped by design).

The first conflict pass at R1 reported 41 rows, 35 of them free-text paraphrases of `expires_after` and `instance_mode_determined_by`. I set `compare: false` on the four free-text predicates. That dropped the false positives and also removed true ones I cannot detect now. The belief order for intended behaviour (docs and maintainer statements) never fires, for the same reason.

One conflict is not stored. A fresh R2 container started with `MEMOS_INSTANCE_URL` set came up PUBLIC, although the R2 docs say that variable no longer changes access. No R2 `ui` observation of it is stored.

## 6. Keeping up: R1 to R2

An update has to be cheaper than a rebuild, so I re-extract only changed and added sources (D8). The delta (`docs/delta_r1_r2.md`):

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

The rules, in order. An R1 fact whose source has an unchanged R2 twin gets an evidence row on the twin and stays valid. Changed and added sources go through the same extraction as R1. A triple that equals a fact valid at R2 extends it; any other triple is new, with `valid_from=R2`. An R1 fact left with no evidence at R2 is a retirement candidate. Canon runs first, so a candidate that merges with a new fact is rescued. The rest get `valid_to=R1` and `status=retired`.

Counts (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/update_R2_cold.json`): 357 facts valid at R1 and 617 at R2, of which 252 are carried over and 365 are new. There were 111 retirement candidates, 6 rescued by canon and 105 retired, 31 of them with a replacement on the same subject and predicate. An admin reading a private memo is retired at R1 (facts 274, 275) and current at R2 (113, 779). The RSS fact (30) is retired at R1, and fact 398 says RSS is gone at R2 (PR #6243).

Incremental update against a full rebuild at R2, each run once, the rebuild on a copy of the db with an empty LLM cache (`out/rebuild_R2_stats.json`):

| | Incremental | Full rebuild | Saving |
|---|---|---|---|
| LLM calls | 86 | 107 | 19.6% |
| Wall seconds | 698.5 | 837.0 | 16.5% |
| Cost, notional USD | 4.005 | 4.543 | 11.8% |

The saving is modest. About 70% of the R2 sources are new or changed, and a batch costs about 100k input tokens of fixed CLI context whether it is full or not, so sending 496 of 716 chunks does not cut the bill by 31%. With 5% of the product changed the incremental path would win by far more.

The staleness guard (`tests/test_staleness.py`, on a fixture and a copy of the real db) has three checks: no current fact lacks evidence at its latest release, as-of queries filter correctly in both directions, and every retired fact has `valid_to=R1` and an R1 evidence row. Violations on the real db: 0, 0 and 0.

By exact normalised triple, 212 of 617 incremental facts are in the full db (0.344) and 212 of 544 full facts are in the incremental db (0.390) (`out/compare_R2.json`). I think that says more about the extractor than the update, since two haiku runs with different batches phrase most facts differently. **I did not measure semantic agreement**, so I cannot claim the incremental db matches the full rebuild. Also, confidence is recomputed from evidence at the newest release, so R1 queries see the R2 value for facts that live on (TODO in D8).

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

The pre-classifier is plain code. The planner is Sonnet and decides routes and sufficiency in one call, for at most three rounds. The live route runs last in a round so it can use endpoint strings from retrieved code, docs and tests. An unsupported sentence becomes "unknown" with a list of what is missing. The prompts forbid prior knowledge of the product. I cannot prove the model does not use any, but the scorer checks that cited ids exist and match the release.

### The live investigator

For "what happens if" questions that stored evidence cannot answer, the agent calls an investigator (`docs/live_investigator.md`). It acts on a fresh Memos container with only the users seeded: one Sonnet call per step, strict JSON, at most 8 steps, through Playwright. Guards live in code: tool and actor allow-lists, and an origin guard that aborts any request outside the sandbox. Page text goes through `brain.redact.mask` first. A global semaphore caps live sandboxes at 3. It never writes `brain.db`; a caller that wants observations kept calls `persist`.

Measured on two real runs, no cache hits (`docs/live_investigator.md`):

| Run | Steps | Container start | Seed | Per model step | Total |
|---|---|---|---|---|---|
| R1 pub, private memo read by bob and guest | 4 | 1.08 s | 0.67 s | 10.3 to 12.3 s | 46.6 s |
| R2 priv, public memo, guest, flip access | 8 | 1.06 s | 0.68 s | 10.1 to 19.2 s | 104.3 s |

Smoke a (R1) gave the expected answer: bob 403, guest 401 on a private memo. Smoke b (R2) was an honest partial: it found no field to flip access with, and said so. My hint for it was partly wrong (the GENERAL setting), so it tells me about hint quality, not the tool. The investigator cannot click, type, or wait for an element, so a UI-only flow is out of reach.

### Two real wrong first routes

From the dev-split traces of the baseline run, `out/traces/dev_base_r1/` (gitignored; counts in `out/eval/dev_base_r1/det_scores.json`).

**q-028, "The 0.30 docs say I can disable the PUBLIC visibility option in instance settings. Where exactly is that setting?"** The code route guessed an identifier (`disallowPublicVisibility`) and got 0 hits. The graph route (24 hits, including issue #3041) and image route (6) carried the gold answer ("no such setting in 0.30, three docs pages say there is one"), in 3 calls and 39.2 s. The empty code search wrote no `not_found` probe (`absent_probe` is 0.0 in the baseline).

**q-034, "Can I protect a 0.30 share link with a password?"** Gold behaviour is unknown. Round 1 ran four routes and got 23, 9, 10 and 16 hits. The code route returned `MemoService` rows from the proto at `81c54b0`, not the `MemoShare` message, which reached the pack only in round 3. The answer matched the gold status, in 4 calls and 50.09 s, after the whole three-round budget. The code route returned ten hits every time, so a hit count says nothing about whether they help. Looking up a symbol the slice map knows before running `rg` would fix it; I did not build that.

## 8. Consumers: test author and triager

Both consumers use the brain only and never see the repos. The shared context packer has hard token budgets: 3,000 tokens for the test author and 1,500 per report for the triager. The agent uses the same packer; the q-034 dev trace shows 85 items kept at 6,000 tokens, two issues dropped, one truncated. The test author (`brain testgen`) writes a Playwright pytest file for a feature, runs it against R2, and gets one repair round. The triager (`brain triage`) labels a bug report duplicate (cites the issue), regression (cites an R1 fact and the R2 change) or expected (cites a fact or doc).

## 9. Evaluation

### The question set

Sixty-seven questions in seven kinds, frozen before any tuning: live 20, adversarial 9, conflict 9, change 8, behaviour 7, procedure 7 and unknown 7 (`eval/questions.yaml`). `eval/FROZEN` holds the sha256 `ab3529b89b13840b26add7b7dae17af28247ef4af7430668be7c294394452781`. The split is `eval/split.yaml`, 39 dev and 28 test, `random.Random(42)`, stratified by kind. I tune on dev outputs only and do not read test outputs until the final run.

My first question set was written by an executor that could read `brain.db`, so gold answers could echo what the brain stored. I threw it away (sha256 `9a42241e...71e7`, archived in `eval/archive/`). The second was written by a separate executor that saw only the upstream repos, GitHub and running containers. Gold evidence is raw locators (doc path, code symbol, PR number, or an observed request and status), not brain ids.

### The leak check, and where it missed

Live-kind questions should need the live route. A separate verifier checked all 20 against `brain.db` read-only (`eval/leak_check.yaml`). The first draft failed: the R1 crawl had already scripted the share lifecycle, so four of five R1-only live questions were answerable from stored rows. The author revised the set twice, then I froze it.

On the 12 R1-side live questions I use two readings. "Reader": could a competent reader give the gold answer from stored rows. "Strict": is every claim literally in a retrieved row. Not answerable scores 1, partial 0.5, answerable 0, target 7 of 12.

| Reading | Not | Partial | Answerable | Tally (target 7.0) | Result |
|---|---|---|---|---|---|
| reader | 2 | 6 | 4 | 5.0 | missed |
| strict | 3 | 8 | 1 | 7.0 | met |

The 8 R2-only live questions score 0.5 (reader) and 3.5 (strict) against the R2 build. By the harsher reader reading I missed my own target. I report both, and stopped revising, because another round would shape the questions to the brain I had.

### The triage set

I rebuilt this set once. The first version had 13 bugs and one regression, so a triager could score 12 of 13 by never saying "regression". The second set (`eval/bugs.json`, sha256 `c1ac51e8e170a728dfbf04191a74a1673cb4ff99a47d8958fc0615e58d598de6`) has 21 real reports: 11 `bug_not_regression`, 4 `expected`, 3 `duplicate`, 3 `regression`. The majority class is 11 of 21, 52%.

I reproduced the three regressions on running containers (`eval/bug_repro/`): #6419 (deleting a memo leaves its comments, worked at R1, broken at R2), #6399 (a YouTube link preview, same shape), and #6603 (the 26.11 migration aborts on MariaDB, which exists only from 26.11.1; R1 and R2 both work). **None of the three is in the visibility slice.** I searched for in-slice ones: 237 commits by title, the bodies of 135 merged PRs, about 30 issue keywords and the release notes of 26.10.0 to 26.11.3. The in-slice fixes I found were already broken at R1. With no 0.31.x releases, "regression" means against R1 facts. Per `eval/bugs.README.md`, two duplicates are off-slice and two `expected` labels rest on soft evidence.

### Scoring

Deterministic checks run on every answer (ids exist, release matches, unknowns match gold, no R1-only fact served as current, gold locators cited or retrieved). LLM judging is a second layer, not ground truth.

## 10. Results

<!-- results:start -->
All 67 questions, one run per configuration, graded by LLM consensus of two blind judges (haiku and local qwen2.5:7b). Where the judges map to the same label, that label stands. Where they differ the answer is "disputed" and gets half credit. Accuracy is mean credit. This is consensus, not ground truth. Source: `out/results.md`, generated by `brain score`; answers in `out/eval/<run>/answers.jsonl`, judgments in `out/judge_log.jsonl`.

| Config | n | Accuracy | correct / partial / wrong / disputed |
|---|---|---|---|
| full@R2 | 36 | 0.51 | 5 / 12 / 4 / 15 |
| no-graph@R2 | 36 | 0.53 | 6 / 11 / 4 / 15 |
| no-live@R2 | 36 | 0.50 | 7 / 9 / 7 / 13 |
| no-memory@R2 | 36 | 0.50 | 5 / 10 / 5 / 16 |
| full@R1 | 31 | 0.45 | 1 / 6 / 4 / 20 |
| full, R1 and R2 questions combined | 67 | 0.48 | 6 / 18 / 8 / 35 |
| same, test split only | 28 | 0.52 | 5 / 7 / 4 / 12 |

The R2 runs cover the 36 questions that touch R2. The R1 run covers the other 31.

Per kind (accuracy, full R1+R2 combined, and full@R2):

| Kind | n | full R1+R2 | full@R2 |
|---|---|---|---|
| adversarial | 9 | 0.56 | 0.62 |
| behaviour | 7 | 0.43 | 0.33 |
| change | 8 | 0.44 | 0.44 |
| conflict | 9 | 0.39 | 0.33 |
| live | 20 | 0.45 | 0.50 |
| procedure | 7 | 0.50 | 0.50 |
| unknown | 7 | 0.71 | 0.88 |

Live questions split by the leak class from section 9. "Reader A" means a competent reader could answer from stored rows.

| Live questions | full@R2 | no-graph | no-live | no-memory | full@R1 | full R1+R2 |
|---|---|---|---|---|---|---|
| reader A | 0.56 (n=8) | 0.50 | 0.44 | 0.44 | 0.50 (n=3) | 0.55 (n=11) |
| reader P or N | 0.25 (n=2) | 0.25 | 0.25 | 0.25 | 0.36 (n=7) | 0.33 (n=9) |

Deterministic checks: `ids_exist`, `release_ok` and `stale_free` are 1.00 in every configuration. `recall_cited` is 0.32 for full R1+R2.

The judges agree weakly: kappa 0.314, raw agreement 0.549 over 175 answers. 35 of the 67 combined answers are disputed and take half credit. Both judges match my stored label on 5 of 5 calibration items, too few to say more than that they are not random.

- **The ablations show no meaningful effect at this n and judge noise (kappa 0.31).** R2 accuracy spans 0.50 to 0.53 across four configurations on 36 questions, and no-graph scored slightly higher than full. I read that as no measured benefit from the graph, not as harm.
- **Flips.** No ablation has a correct-to-wrong flip. One wrong-to-correct flip, q-006 under no-live, with the same routes and 8 retrievals in both.
- **no-memory could not matter.** A read-only query on `brain.db` returns 0 facts with `created_by` in (`live`, `correction`). All 722 are `ingest`.
- **Live questions are not a clean test of the live route.** Eight of the ten R2 live questions are reader class A.
- **The full@R2 rows were carried over from an earlier pass** (run wall 0.0 s, about ten times the tokens of the other configs; an inference), so its calls, wall and tokens are not comparable.
- **Test split.** It errored mid-run on the usage limit and was rerun with no agent code changes in between (`git diff --stat 653024b..HEAD` over the agent, retrieve, pack, render, evalrun, score_det and llm modules is empty; `llm.py` changed earlier, in 99ffc73, with no change to prompts or cache keys). The first M6 pass used the old `llm.py`.

### Dev-split runs before the final pass

The R1 dev baseline (19 questions, `out/eval/dev_base_r1/det_scores.json`) had `behaviour_exact` 0.368. After one tuning round (commit 997776f, `out/eval/dev_t1_r1/det_scores.json`) it was 0.421, one question out of 19: noise. Mean wall per question was 67.8 s. `recall_cited` is 0.302 and `recall_retrieved` 0.917, so the agent often retrieves the gold source and does not cite it. The R2 tuning rerun hit the usage limit with 8 errors of 20 (`out/eval/dev_t1_r2/det_scores.json`) and I do not use it.

### Triage on the 21 bugs

Source: `out/triage_report.md`, `out/triage2_report.md`. v1 packs brain context and labels in one call. v2 reserves 40 percent of the budget for doc facts and sections, adds a sufficiency test, and for gated bugs reproduces the report live on R1 and then R2.

| | v1 | v2 |
|---|---|---|
| accuracy | 11/21 = 52.4% | 10/21 = 47.6% |
| majority baseline (always `bug_not_regression`) | 11/21 = 52.4% | 11/21 = 52.4% |

| label | ref n | v1 precision | v1 recall | v2 precision | v2 recall |
|---|---|---|---|---|---|
| duplicate | 3 | 0.25 | 0.33 | 0.25 | 0.33 |
| regression | 3 | 0.00 | 0.00 | 0.00 | 0.00 |
| expected | 4 | n/a | 0.00 | 0.00 | 0.00 |
| bug_not_regression | 11 | 0.62 | 0.91 | 0.69 | 0.82 |

Diagnosis (`docs/triage_diagnosis.md`, 7 bugs, no model call): issue and PR rows took 38 to 88 percent of the 1,500-token budget and docs were cut last, and the rubric never told v1 to weigh design intent. For the three regressions the brain holds no R1 behaviour fact. v2 run: 10 of 21 bugs reached the gate, 8 were reproducible, 16 live investigations; 117 model calls (10 cached), 266,774 tokens in, 29,452 out, 598 s wall. v1: 21 calls (18 cached), 82,596 tokens in, 9 s wall.

Caveats. v2 was designed after I saw v1 on the same 21 bugs, with no held-out set, so its number is optimistic, and one bug moves accuracy by 4.8 points. I fixed three defects in the sufficiency test after inspecting all 21 bugs, with no threshold tuned. bug-10 (pinned memos) and bug-18 (PDFs) have no intent text anywhere in the brain, so no context change can reach them. Neither version beats the majority baseline, and both miss all three regressions. The triager's value is not demonstrated; only the evidence packing and live reproduction loop work end to end.

### Live findings kept, a rerun, and one correction

Source: `out/m5_demo.md`, `out/m5_retriage.json`, on copies of the db.

- **Live findings as facts.** The v2 triage run wrote 106 facts with `created_by='live'`: 39 retired at R1, 24 open from R1, 43 from R2. Only `triage2.py` calls `persist`; `brain ask` does not.
- **A rerun skips the live look.** Same two bugs triaged twice:

| bug | run | model calls | investigations | tokens in / out | wall s | label |
|---|---|---|---|---|---|---|
| bug-19 | first | 8 | 2 | 15,837 / 1,351 | 26.0 | bug_not_regression |
| bug-19 | second | 1 | 0 | 4,316 / 171 | 3.6 | bug_not_regression |
| bug-20 | first | 11 | 2 | 23,041 / 3,605 | 62.9 | bug_not_regression |
| bug-20 | second | 1 | 0 | 4,543 / 410 | 0.2 | bug_not_regression |

Labels are unchanged. bug-20's 0.2 s is a cache hit. The second run reads stored facts, so the gate is skipped. Two bugs is a demonstration, not a rate.

- **`brain correct`.** On q-006 (both judges `wrong`) the agent said a comment on a public memo is public; gold says it defaults to private. I corrected fact 140 with text I wrote from the gold answer and the R2 docs, with no maintainer check. The answer moved toward gold but adds "plus an instance admin", so it is still not right. A false correction to `fact:304` was rejected, because ui, code and doc evidence agree with the old fact.

### Test generation

Source: `out/tests/RUN.md`. One feature only: a share link on a memo, against R2, with no repo access. The packer kept 61 items at 3,000 of 3,000 tokens and dropped 56. The generated test passed on attempt 1 and ran in 6.1 s; the whole command took 17 s. One feature says nothing about a pass rate.

## 11. Scope: what I cut

- **Procedure replay.** The replayer that runs a saved procedure with no planning call is not built. The seven `procedure` questions test what the agent knows, not what it saved.
- **Three repeats cut to one.** Every difference here is a single-run difference.
- **Usage-limit pauses and token burn.** The build hit four five-hour usage-limit pauses and then a weekly limit (counted from my own session, not a log). Probable cause: every `claude -p` call carried the harness context. A scratch probe (not committed) of three identical tiny haiku prompts measured 84,954, 84,951 and 98,399 input tokens. After adding `--strict-mcp-config --setting-sources "" --disable-slash-commands` and a clean working directory (commit 99ffc73), all three measured 650. One sonnet call after the fix measured 617, with no before figure. The notional costs above (2.758, 4.005 and 4.543 USD) and the token counts in `docs/update_r2.md` include the overhead, so absolute token counts are inflated and the token columns in the results mix runs from before and after the fix. The incremental against full ratios are unaffected.
- **`brain.db` share tokens are masked.** The committed copy is `data/brain_public.db`, from `scripts/export_public_db.py`, which masks every text column with `brain.redact.mask` and refuses to write if any value still matches. The root `brain.db` is not committed.
- Not attempted: whole-product coverage, image embeddings, multi-tenant serving, a UI for the brain, the mysql and postgres drivers.

## 12. Another week

1. **Measure semantic agreement between the update and a rebuild.** The update is cheaper by 16.5% of wall time, but exact-triple agreement of 0.34 and 0.39 is uninterpretable. A hand-labelled sample of 100 facts, or a judge calibrated on 20 of them, would fix that.2. **Make the code route symbol-aware and write `not_found` probes** (q-034, q-028).
3. **Fix the triager's evidence, then the judges.** Add intent text for the bugs that have none, build a held-out bug set, then add hand labels on the 35 disputed answers.
4. **A procedure replayer, then an investigator that can click** (R2 smoke b).

## 13. What I do not defend

- The 15-of-15 canon spot check, which I graded myself.
- 67 questions, 28 in test, about 4 per kind: a one-question difference looks like an effect.
- The leak check, which missed the reader target.
- The triager: neither version beats the majority baseline.
- Any ablation effect. Kappa is 0.314 and 35 of 67 answers take half credit.
- One run per config, no variance estimate.
- Cross-source agreement: only 34 of 617 R2 facts have two or more source types.
- The extractor and answer model are the same family, so a shared bias would not show as a disagreement.
