# Design: a release-aware brain for one slice of Memos

I built a knowledge layer for a web product. It reads the docs, the running app, the code, the tests and the issue tracker. It keeps what it learned in one SQLite file, and it answers questions with evidence and a release number. The product is [Memos](https://github.com/usememos/memos). The slice is memo visibility and sharing. This document says what I built, why, what I measured, and what I cut.

Every number below is measured unless it says otherwise. Each one points at the doc or artifact that holds it. Where I could not source a number, I left it out.

## 1. The release pair and the slice

I picked Memos 0.30.0 (R1, released 2026-07-26) and 0.31.0 (R2, released 2026-09-19). There are no 0.31.x patch releases. The next tags after 0.31.0 are 26.10-rc.1, 26.10.0 and 26.11.x, so bugs in R2 are fixed in the 26.x line. That matters for the triage set in section 9.

I chose this pair because the visibility model itself changes in the window. R2 adds spaces. Who can read a memo now depends on space membership as well as PRIVATE, PROTECTED and PUBLIC. R2 also drops the RSS feed, stores the access mode as a setting instead of deriving it from `MEMOS_INSTANCE_URL`, and moves a large part of the server tree (`server/router/api/v1/` became `server/api/v1/`). The other two adjacent pairs I skimmed, 0.31.0 to 26.10.0 and 26.10.0 to 26.11.0, are mostly editor work, API renaming and a router swap. Evidence for the pick, including four gates that all passed, is in `docs/decisions.md` D1.

The slice is deep on purpose. A brain that covers all of Memos shallowly cannot say anything a reader would trust about who can see what. A brain that covers visibility and sharing well can be checked against a running container, and I did check it that way.

## 2. Sources and ingest

Five source types feed the brain. Parsing, diffing, crawling and indexing are plain code. The model is not involved in ingest.

| Type | What goes in | R1 count | Artifact |
|---|---|---|---|
| doc | 23 pages split on headings | 97 sections | `docs/ingest_r1.md` |
| code | 46 files, Go chunked by symbol | 382 chunks | `docs/ingest_r1.md` |
| test | one per `Test...` function, 9 files | 47 | `docs/ingest_r1.md` |
| issue, pr | keyword and rank selection from the tracker | 145 issues, 105 PRs | `docs/ingest_r1.md` |
| ui | Playwright crawl of the slice as admin, user and guest, in public and private mode | 244 observations | `docs/live_r1.md`, D4 |

R1 ends at 1,106 sources once the crawl observations and screenshots are counted (`brain backfill-versions` wrote 1,106 `source_version` rows, D7). R2 has 1,385 sources (`docs/ingest_r2.md`). Of those, 505 are unchanged from R1 and are copied by identity, and 880 are fresh: 292 changed and 588 added (`docs/delta_r1_r2.md`, `out/delta_R1_R2.json`). The other 61 R1 sources are gone at R2.

Two choices here are worth stating. First, the build-time crawl is evidence of type `ui`, and the word `live` is reserved for what an investigation does at query time (D4). Second, the code ingester follows renames. A path is keyed by its R1 name, so `server/api/v1/memo_service.go` at R2 is the same source as `server/router/api/v1/memo_service.go` at R1 (D2, D7). Without that the delta would call 18 renamed files 18 deletions and 18 additions.

What I cut at ingest, all measured in `docs/ingest_r1.md`: the mysql and postgres drivers (they duplicate sqlite), most of `web/src` (11 hand-picked files), and any issue outside a ranked top 70 for extraction. I did not fetch issue comment threads.

## 3. The model of knowledge

The schema is small on purpose.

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

A `node` is a source, a release or an entity. A `fact` is a (subject, predicate, object) triple with a confidence, a validity range and a status. A fact without a verbatim evidence span is dropped at ingest, so every statement the brain makes can be traced to a source id and a quote. `probe` records absence. "I looked for a password option on share links and did not find one" is a probe with result `not_found`. "I never looked" means there is no probe row. The agent can tell those two apart, and it must, because "unknown" and "no" are different answers. `conflict` keeps disagreements instead of hiding them. `text_fts` is the FTS5 index over every source. `source_version` gives each source a release-free key and a normalised content hash, so the delta engine can say "unchanged" (D7). `update_log` counts what an incremental update did that the rows alone cannot show.

Confidence comes from source type. Query-time live observations and build-time crawl observations start at 0.95, tests at 0.90, code at 0.85, docs at 0.70, issues at 0.50, plus 0.05 for each extra agreeing source type, capped at 0.99 (D4). The belief order for what the app does is live, ui, test, code, docs, issue. The reason is plain: the running app is the thing the user touches, and the docs are a claim about it.

Validity is by release. `fact.valid_to` is the last release the fact holds, so a fact retired at R1 still answers R1 questions (D8). Rows and evidence are never deleted. "As of R1" and "as of R2" queries both work from the same file.

## 4. Extraction and canonicalisation

Haiku extracts facts, one batched call per group of chunks, strict JSON out. It sees only the chunks in its batch. I do not call it per fact, because a `claude -p` call costs about 9 to 11 seconds before it does anything (D3).

At R1 the first extract returned 402 facts from 488 chunks in 62 batches. Thirteen failed validation, all `span_not_verbatim` (3.2%). The remaining 389 merged into 276 distinct triples. Add 126 crawl facts, which come from 55 deterministic rules over the status codes of the crawl and use no model, and the old db held 406 facts (`docs/facts_r1.md`, 62 calls, 6,274,518 tokens in, 209,422 out, 478.8 s, 2.758 USD notional on the subscription).

The 406 facts had the same claim written several ways. "never, when no expire time is set" and "never, when expires_ts is nil" are one fact. So the next step is canonicalisation: a closed vocabulary of 55 entities with aliases, exact duplicate merging without a model, and then a haiku pass over (subject, predicate) groups that returns equivalence classes. Guards run after the call and reject rather than repair. Every id must appear exactly once. Polarity words and number sets must match inside a class. A keyed object's key must overlap its neighbours. A rejected class stays unmerged (`docs/canon_r1.md`).

The result: 406 facts became 357 at R1 (352 after canon, plus 5 doc-versus-app pairs imported from the conflict step). The model merged 15 classes and absorbed 20 facts, with 11 exact duplicates merged before it. I spot-checked 15 of the 26 merged facts by reading the original objects, with `random.Random(42)`. All 15 were correct. That is a small sample, and an earlier sample from a first run had one wrong merge, where a canonical phrase dropped the condition "when share_token is sent". The guards check polarity and numbers, not qualifiers, so they would not have caught it. I wrote that down in `docs/canon_r1.md` and did not tighten the prompt.

The reason to canonicalise is that a graph hit can say "docs, code and the running app agree". How well did that work? I counted facts with evidence from at least two source types, over all evidence a fact has, with issues and PRs counted as one type, from the committed `data/brain_public.db`:

| Release | Facts valid | >= 2 source types | >= 3 source types | Single-type |
|---|---|---|---|---|
| R1 | 357 | 45 | 14 | 87.4% |
| R2 | 617 | 47 | 15 | 92.4% |

(Measured by a read-only query over `data/brain_public.db`, same data as the root `brain.db`. `docs/canon_r1.md` and `docs/update_r2.md` report 35 and 10 at R1 and 34 and 10 at R2, because they count only evidence that exists at that release. The all-evidence counts above include evidence on facts that carry over from R1.)

So 92% of R2 facts rest on one source type. That is the honest state of cross-source joining. Facts that exist in a doc and in the code are usually phrased differently, and the closed vocabulary does not cover the keyed audience objects (`guest: yes`, `admin: yes`) that carry most of the visibility claims. `docs/canon_r1.md` lists what I would try next. My original target was 15 facts with three or more types at R1. I reached 10 by the release-filtered count and I did not force merges to get to 15.

## 5. Conflicts: where the docs disagree with the app

The spec asked for at least one real doc-versus-app conflict. There are six at R1 and two at R2.

R1 (`conflict` rows with release R1, `docs/facts_r1.md`):

1. Three docs pages (`faq.mdx`, `usage/sharing.mdx`, `configuration/security.mdx`) say you can disable PUBLIC visibility in instance settings. The admin settings pages have no such control and the code has no such field. The FAQ is wrong about 0.30.
2. `getting-started.mdx` says registration stays disabled. A fresh instance accepts anonymous sign-up and returns 200.
3. `usage/sharing.mdx` says a share link signs attachment URLs so images load for anonymous viewers. The share page asks for the file without a `share_token` and gets 401.
4. `usage/sharing.mdx` says a PRIVATE memo is readable only by its owner. An admin gets 403 reading alice's private memo directly, but can mint a share link on it and read it that way.
5. The docs say the share dialog has an "Open image" button. The UI has an icon button named "Share as image".
6. A detected conflict: the crawl says an admin cannot read a private memo (403), a fileserver code chunk says an admin can. The crawl wins by rule. I think both are true, since the code line is about attachments. I left it recorded.

R2 (`docs/update_r2.md`):

1. `usage/sharing.mdx#safe-sharing-habits` still tells the reader to disable public memos in Instance Settings. The app has no such control at R2 either. Winner: ui.
2. `admin/users-roles.mdx` says instance administration does not grant access to private or members-only content. The crawl shows an admin reading a private memo with 200. Winner: ui. The CHANGELOG at R2 says admins can now read private memos, so the docs also contradict themselves. Docs against docs is skipped by design because it is the same source type.

The first conflict pass at R1 reported 41 rows. Thirty-five were free-text paraphrases of `expires_after` and `instance_mode_determined_by`. I set `compare: false` on the four predicates whose object is free text. That dropped the false positives and also removed a class of true ones I cannot detect now. The belief order for intended behaviour (docs and maintainer statements) is implemented but never fires, for the same reason.

One doc-versus-app conflict is not stored. A fresh R2 container started with `MEMOS_INSTANCE_URL` set came up PUBLIC, although the R2 docs say that variable no longer changes access. I saw it during the crawl. No R2 `ui` observation of it is stored, so I did not write a conflict for it. It is a gap in what the brain knows.

## 6. Keeping up: R1 to R2

An update has to be cheaper than a rebuild or nobody will run it. The design: classify R2 sources against R1 with `source_version`, re-extract only changed and added sources, and move every fact through a small set of rules (D8).

The delta (`docs/delta_r1_r2.md`):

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

The rules, in order. An R1 fact whose source has an unchanged R2 twin gets an evidence row on the twin and stays valid. Changed and added sources go through the same selection, prompt and validator as R1. A triple that equals a fact valid at R2 extends it. Any other triple is new, with `valid_from=R2`. An R1 fact left with no evidence at R2 is a retirement candidate. Canon then runs over the groups that got a new fact, before anything is retired, so a candidate that merges with a new fact is rescued. The rest get `valid_to=R1` and `status=retired`.

Counts (`docs/update_r2.md`, `out/update_R2_stats.json`, `out/update_R2_cold.json`): 357 facts valid at R1 and 617 at R2, of which 252 are carried over and 365 are new. There were 111 retirement candidates. Canon rescued 6. 105 were retired, and 31 of those have a replacement on the same subject and predicate. The two cases I checked by hand: an admin reading another user's private memo is retired at R1 (facts 274, 275) with the R2 fact current (113, 779). The RSS exposure fact (30) is retired at R1, and fact 398 says RSS is gone at R2, citing `CHANGELOG.md` and PR #6243.

Incremental update against a full rebuild at R2, each run once. The rebuild ran on a copy of the db with an empty LLM cache (`out/rebuild_R2_stats.json`):

| | Incremental | Full rebuild | Saving |
|---|---|---|---|
| LLM calls | 86 | 107 | 19.6% |
| Wall seconds | 698.5 | 837.0 | 16.5% |
| Cost, notional USD | 4.005 | 4.543 | 11.8% |

The saving is modest. I expected more. About 70% of the R2 sources are new or changed, so there is not much to skip. A batch also costs about 100k input tokens of fixed CLI context whether it is full or not, so sending 496 of 716 chunks does not cut the bill by 31%. If R2 had changed 5% of the product, the incremental path would win by a lot more. For this pair it wins by a sixth.

The staleness guard has three checks (`tests/test_staleness.py`), run on a fixture and on a copy of the real db: no current fact lacks evidence at its latest release, as-of queries filter correctly in both directions, and every retired fact has `valid_to=R1` and at least one R1 evidence row. Violations on the real db: 0, 0 and 0.

How close is the incremental db to the full rebuild? By exact normalised triple, 212 of 617 incremental facts are in the full db (0.344) and 212 of 544 full facts are in the incremental db (0.390) (`out/compare_R2.json`). That is low. I think it says more about the extractor than about the update, because two haiku runs over the same text with different batches phrase most facts differently. **I did not measure semantic agreement.** That needs a judge or hand labels, and I did not do either. So "the incremental db matches the full rebuild" is not something I can claim. What I can claim is the staleness guard result and the retire, extend and new counts. A known cost: confidence is recomputed from the evidence at the newest release, so R1 queries see the R2 value for facts that live on. I do not keep per-release confidence. There is a TODO in D8.

## 7. The agent

One retrieval agent owns routing and sufficiency. I did not split it into a chain of prompts, because the planner needs to see what the last round found to decide what to ask next.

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

The pre-classifier is plain code. It reads time scope ("on 0.30", "after upgrading"), cues for a live check ("what happens if"), cues for a conflict, and role words. The planner is Sonnet. It chooses routes from graph, text, image, code_rg and live, and in the same call it says whether the evidence so far is enough. A round runs its routes, the hits go back to the planner, and the loop stops after three rounds. The live route runs last in a round so it can use endpoint strings from retrieved code, docs and tests as hints. The validator drops any claim without an evidence id at the right release. A sentence with no evidence becomes "unknown", with a list of what is missing. Every step writes a line to a JSONL trace.

The prompts forbid prior knowledge of the product. I cannot prove the model does not use any. What I can do is check that cited ids exist and that their release matches, and the deterministic scorer does that on every answer.

### The live investigator

For "what happens if" questions that stored evidence cannot answer, the agent calls an investigator (`docs/live_investigator.md`). It gets a goal, a role and a release, and acts on a fresh Memos container with only the users seeded. One Sonnet call per step, strict JSON, at most 8 steps. Tools are `http(actor, method, path, ...)` through Playwright's request context and `browser(actor, route)` in headless chromium. Guards live in code, not in the prompt: tool and actor allow-lists, a single-slash relative path, and an origin guard that aborts every request outside the sandbox. Bodies and page text go through `brain.redact.mask` before anything sees them. A global semaphore caps live sandboxes at 3.

The investigator never writes `brain.db`. It returns observations, and a caller that wants them kept calls `persist`. That keeps parallel eval workers from changing the stored brain.

Measured on two real runs, no cache hits (`docs/live_investigator.md`):

| Run | Steps | Container start | Seed | Per model step | Total |
|---|---|---|---|---|---|
| R1 pub, private memo read by bob and guest | 4 | 1.08 s | 0.67 s | 10.3 to 12.3 s | 46.6 s |
| R2 priv, public memo, guest, flip access | 8 | 1.06 s | 0.68 s | 10.1 to 19.2 s | 104.3 s |

Container start plus seed is about 1.7 s. The cost is the model calls, 10 to 19 s each. Smoke a (R1) gave the expected answer: bob 403, guest 401 on a private memo. Smoke b (R2) was an honest partial. It created the memo, got 401 as a guest, found no field to flip access with, and said so. It did not invent a result. My hint for that run was vague and partly wrong (I pointed it at the GENERAL setting), so the run tells me about hint quality and not about the tool. Hints from retrieved code are the whole product knowledge the investigator has.

The tool cannot click, type, or wait for an element. A flow that needs the UI to act has to be an API call. I will come back to that in the scope section.

### Two real wrong first routes

These come from the dev-split traces of the baseline run, `out/traces/dev_base_r1/` (traces are gitignored, the counts are in `out/eval/dev_base_r1/det_scores.json`). IDs are masked.

**q-028, "The 0.30 docs say I can disable the PUBLIC visibility option in instance settings. Where exactly is that setting?"** The pre-classifier raised a conflict cue. The planner's first round named four routes. The code route guessed an identifier.

```
PLAN r1  missing: exact name and location of the setting in the 0.30 settings UI;
         whether the setting exists in the code or only in docs
  code_rg | disallowPublicVisibility DisallowPublicVisibility | locate the instance setting field ...
RETR r1 code_rg n=0
RETR r1 graph   n=24  ids: doc:R1:usage/sharing.mdx#safe-sharing-habits, doc:R1:faq.mdx#can-i-disable-public-memos, issue:#3041
RETR r1 image   n=6   ids: ui:R1:pub:admin:setting_system, ui:R1:priv:admin:setting_system
PLAN r2  enough=True
END      status=answer behaviour=answer_with_conflict calls=3 wall_s=39.2
```

The guessed code identifier found nothing, 0 hits. That empty result is information: no such field exists. The graph route returned the three doc claims and the recorded conflict, and the image route returned the admin settings screenshots, which show no such control. Round 2 judged the evidence enough, and the answer was "no such setting in 0.30, three docs pages say there is one", which is the gold behaviour. The first route was wrong in the sense that it guessed a name and missed. The loop still worked because the other routes in the same round did not depend on the guess. What the loop did not do is write a `not_found` probe for the empty code search (the dev score `absent_probe` is 0.0 in the baseline).

**q-034, "Can I protect a 0.30 share link with a password?"** Gold behaviour is unknown, with "no password field on MemoShare" as the missing item. Round 1 ran four routes and got 23, 9, 10 and 16 hits. The code route searched `MemoShare share password` and returned `MemoService` rows from the proto, not the `MemoShare` message.

```
PLAN r1  missing: whether share link creation offers a password option in 0.30.0
RETR r1 code_rg n=10 ids: ...memo_service.proto@81c54b0#MemoService.* (x3)
PLAN r2  enough=False  missing: explicit confirmation that no password field exists on MemoShare create
RETR r2 code_rg n=10 ids: ...#MemoService.* (x3)         <- same miss, new query
RETR r2 code_rg n=10 ids: ...#MemoService.*, ...#MemoShare
PLAN r3  enough=False  missing: explicit confirmation ... (rounds 1-2 gave no direct code or not_found result)
RETR r3 code_rg n=10 ids: ...#MemoShare, ...#CreateMemoSh...
END      status=unknown behaviour=unknown calls=4 wall_s=50.09
```

The code route returned ten hits every time, so a hit count says nothing about whether the hits help. It took until round 3 to get the `MemoShare` message into the pack. The answer was "I found no sign that a 0.30 share link can be password-protected" with the options that do exist, and the status matches the gold. So the fix worked, late, and it spent the whole three-round budget to do it. The cheaper fix is a deterministic one: when a question names a message or symbol the slice map knows, the code route should look up the symbol first and run `rg` second. I did not build that.

## 8. Consumers: test author and triager

Both consumers depend on the brain's interface only. They never see the repos. The context packer is a shared module with hard token budgets (about chars divided by four): 3,000 tokens for the test author and 1,500 per report for the triager. It ranks current facts first, then procedures, then evidence snippets, and it logs what it dropped. The agent uses the same packer, and the dev trace for q-034 shows its log: 85 items kept at 6,000 tokens, two issues dropped, one truncated.

The test author takes a feature name, pulls context from the brain, writes a Playwright pytest file, runs it against R2, and gets one repair round if it fails. The triager takes a bug report and labels it duplicate (cites the issue), regression (cites an R1 fact and the R2 change) or expected (cites a fact or doc). The CLI names are `brain testgen` and `brain triage`. Results for both come from the final run and are not in this document yet. They are in `out/results.md` once generated.

## 9. Evaluation

### The question set

Sixty-seven questions in seven kinds, frozen before any tuning. The kinds are live 20, adversarial 9, conflict 9, change 8, behaviour 7, procedure 7 and unknown 7 (counted from `eval/questions.yaml`). `eval/FROZEN` holds the sha256 `ab3529b89b13840b26add7b7dae17af28247ef4af7430668be7c294394452781`. The split is `eval/split.yaml`, 39 dev and 28 test, `random.Random(42)`, stratified by kind. I tune prompts and heuristics on dev outputs only and I do not read test outputs until the final run.

The independence story matters more than the count. My first question set was written by an executor that could read `brain.db`, so gold answers could echo what the brain stored. I threw it away (sha256 `9a42241e...71e7`, archived in `eval/archive/`). The second was written by a separate executor that saw only the upstream clone, the docs repo, GitHub and its own running containers. Gold evidence is raw locators (doc path and heading, code path and symbol, PR number, or an observed request and status on a container), not brain ids, so the brain cannot grade itself. The deterministic scorer resolves the locators to ids with `brain/locators.py`.

### The leak check, and where it missed

Live-kind questions are supposed to need the live route. I checked all 20 against `brain.db` with read-only queries, done by a separate verifier (`eval/leak_check.yaml`). The first draft failed: the R1 build-time crawl had already scripted the share lifecycle, so four of five R1-only live questions were answerable from stored rows. The author revised the set twice. Then I froze it.

The final check on the 12 R1-side live questions has two readings. A "reader" reading asks whether a competent reader could give the gold answer from stored rows. A "strict" reading asks whether every claim is literally in a retrieved row. Score: not answerable 1, partial 0.5, answerable 0, target 7 of 12.

| Reading | Not | Partial | Answerable | Tally (target 7.0) | Result |
|---|---|---|---|---|---|
| reader | 2 | 6 | 4 | 5.0 | missed |
| strict | 3 | 8 | 1 | 7.0 | met |

The 8 R2-only live questions score 0.5 (reader) and 3.5 (strict) against the R2 build. So by the reader reading I missed my own target, and that is the harsher of the two readings. I count strict as meeting the target and reader as missing it, and I report both. I stopped revising there. Another round of rewrites would be me shaping the questions to the brain I had, and the set was already frozen twice over. The consequence is that live-kind accuracy in `out/results.md` is split by this file: a live question that a reader could answer from stored rows is not a clean test of the live route.

### The triage set

I rebuilt this set once as well. The first version had 13 bugs and exactly one regression, off the visibility slice, so a triager could score 12 of 13 by never saying "regression". The second set (`eval/bugs.json`, sha256 `c1ac51e8e170a728dfbf04191a74a1673cb4ff99a47d8958fc0615e58d598de6`) has 21 real reports: 11 `bug_not_regression`, 4 `expected`, 3 `duplicate`, 3 `regression`. The majority class is 11 of 21, 52%. I report per-label recall for that reason.

The three regressions I reproduced on running containers (`eval/bug_repro/`): #6419 (deleting a memo leaves its comments, worked at R1, broken at R2), #6399 (a YouTube link preview, same shape), and #6603 (the 26.11 migration aborts on MariaDB, which exists only from 26.11.1). #6603 is not an R1 versus R2 diff. R1 and R2 both work. I kept it because R1 works and the bug is after R1, as the brief allows. **None of the three is in the visibility slice.** I searched the 2026-09-19 to 2026-12-11 window for in-slice ones: 237 commits by title, the bodies of 135 merged PRs, about 30 issue keywords and the release notes of 26.10.0 to 26.11.3. The in-slice fixes I found were already broken at R1. Because there are no 0.31.x releases, "regression" means regression against R1 facts, not against the version a reporter ran.

The `bug_not_regression` label has a defence. Each such item has a one-line reason in the file, and where I could run the bug, R1 shows it (`repro.r1 = fails`) or the feature is absent (404). A triager that says "regression" for a bug that was already there is wrong in a way a QA lead would notice, because the fix then lands in the wrong place. The weaknesses are in `eval/bugs.README.md`, including that two duplicates are off-slice and two `expected` labels rest on soft evidence.

### Scoring

Deterministic checks run on every answer: cited ids exist, release matches, an "unknown" answer matches a gold unknown, no R1-only fact is served as current, and the gold locators are cited or retrieved. LLM judging is a second layer, Sonnet and a local qwen2.5:7b, blind to the config, labelled "LLM-consensus" and not ground truth. Configurations are full, no-graph, no-live and no-memory.

## 10. Results

<!-- results:start -->
pending: filled from out/results.md
<!-- results:end -->

What I can state now is from the dev split only, measured, deterministic scorer, `brain eval --split dev`.

| Run | Questions | behaviour_exact | calls per question | Artifact |
|---|---|---|---|---|
| R1 dev baseline | 19 | 0.368 | 3.684 | `out/eval/dev_base_r1/det_scores.json` |
| R1 dev after one tuning round (commit 997776f) | 19 | 0.421 | 3.737 | `out/eval/dev_t1_r1/det_scores.json` |
| R2 dev baseline | 20 | 0.50 | 3.9 | `out/eval/dev_base_r2/det_scores.json` |

The one tuning round moved R1 dev `behaviour_exact` from 0.368 to 0.421. That is 7 of 19 questions to 8 of 19, so one question. Calls per question rose slightly, from 3.68 to 3.74. I do not claim this is more than noise, and I did not repeat the run. `behaviour_loose` stayed at 0.632 in both. Mean wall time per question in the R1 dev baseline was 67.8 s (`wall_s` in the same artifact), which includes live questions that open a container. The cited-evidence recall is the weak number. `recall_cited` is 0.302 in the baseline and `recall_retrieved` is 0.917, so the agent often retrieves the gold source and fails to cite it.

The R2 tuning rerun hit the usage limit and finished with 8 errors of 20 (`out/eval/dev_t1_r2/det_scores.json`). It is not comparable to the R2 baseline and I do not use it.

## 11. Scope: what I cut

Deep on the visibility slice, live investigation and change tracking. Cut, with reasons:

- **Procedure replay.** The investigator emits a replay trace with parameterised steps, and a signature to detect repeats. The replayer that runs a saved procedure with no planning call is not built. There are seven `procedure` questions in the set, and without replay they test what the agent knows, not what it saved. The time went to the live route and the update.
- **Three repeats cut to one.** The spec called for three repeats of the full R2 run to show variance. I run each config once. Every difference in the results is a single-run difference and I say so wherever I report one.
- **Usage-limit pauses.** They cost about 11 hours across the build and forced several of the cuts. The R2 dev tuning rerun above is one visible casualty.
- **Semantic agreement** between the incremental and full rebuild was not measured, see section 6.
- **Per-release confidence** is not implemented. A TODO in D8.
- **`brain.db` share tokens are masked.** The committed copy is `data/brain_public.db`, produced by `scripts/export_public_db.py`, which runs `brain.redact.mask` over every text column and refuses to write if any value still matches. The root `brain.db` is not committed. The masking means a reader cannot replay a stored share URL, which is the point.
- **Fresh R2 with `MEMOS_INSTANCE_URL` starts PUBLIC**, despite the docs. Observed during the crawl and not stored as a conflict (section 5).
- Not attempted at all: whole-product coverage, image embeddings, multi-tenant serving, a UI for the brain, the mysql and postgres drivers.

## 12. Another week

In order.

1. **A per-question measure of semantic agreement and an answer-level check on updates.** Right now I can say the update is cheaper by 16.5% of wall time and I cannot say it is as good. Exact-triple agreement of 0.34 and 0.39 is a number I cannot interpret. A hand-labelled sample of 100 facts, or a judge calibrated on 20 of them, would turn it into a real number. This comes first because every other claim about the update rests on it.
2. **Make the code route symbol-aware and write `not_found` probes.** The q-034 trace shows three rounds spent on a lookup that a symbol table answers in one step. The q-028 trace shows an empty search that never became a probe, and `absent_probe` is 0.0 on dev. The brain has the schema for absence and the agent does not write to it. Fixing both should help the unknown and adversarial kinds. On R1 dev the adversarial kind scores 0.2 on 5 questions and unknown 0.5 on 2 (`out/eval/dev_base_r1/det_scores.json`), too few to be sure of anything.
3. **A real procedure replayer, then the investigator that can click.** Replay is the cheapest route to a repeatable live answer, and it is what the spec asked for. After that, a click-and-wait tool, because the R2 smoke b failed on a flow only the UI performs.

I put the measurement first because I would rather know what I have than add capability on top of a number I cannot read.

## 13. What I do not defend

- The 15-of-15 canon spot check is a small sample that I graded myself. An earlier sample had one bad merge out of 15.
- The question set is 67 questions, 28 of them in test. Per-kind test accuracy is computed over about 4 questions per kind on average. Differences of one question will look like effects.
- The leak check missed the reader target on the R1 live questions.
- The triage set has three regressions, none in the slice.
- One run per config. No variance estimate.
- A tuning round that moved dev by one question.
- The R2 build has 92% single-type facts. Cross-source agreement claims apply to the small minority that join.
- The extractor and the answer model are the same family. Any shared bias would not show up as a disagreement.
- The time cost of the usage limit: some paths I would have taken are not taken.
