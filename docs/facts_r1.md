# R1 facts (M1c-1)

I turned the R1 sources in `brain.db` into facts with evidence, a confidence and recorded conflicts. Commands: `python -m brain.cli build --release R1 --stage extract`, then `--stage conflicts`. Counts below are read from `brain.db` after the second extract run (the first populated it, the second ran from cache to check idempotence).

## Counts

| | |
|---|---|
| Facts | 406 |
| Evidence rows | 599 |
| `created_by='ingest'` | 406 (400 current, 6 conflicted), of which 126 come from the crawl rules |
| `created_by='live'` | 0, that value is kept for query-time investigations |
| Conflict rows | 6 (5 doc-vs-app imports, 1 detected) |

Facts per predicate, top 10: visible_to 58, reported_issue 43, requires_auth_for 30, endpoint_allows_anonymous 27, role_can 20, grants_access_to 20, expires_after 19, token_valid_after_state_change 18, can_create_share_link 18, exposes_via 17.

Ingest facts by the kinds of source that back them (a fact can have several): code 133, doc 72, issue 58, pr 25, test 23. Confidence spread: 0.5 x70, 0.7 x60, 0.85 x117, 0.9 x21, 0.95 x135, 0.99 x3.

## What the model saw, and what I dropped

488 chunks in 62 batches: all 97 doc sections, all 47 tests, 274 of 391 code chunks, 70 issues and PRs. The model returned 402 facts. 13 failed validation, all `span_not_verbatim` (3.2%). No fact failed on predicate, source id, length or object shape. 389 passed and merged into 276 distinct (subj, pred, obj) facts. Two more drop reasons exist in code (`batch_bad_json`, `batch_llm_failed`) and fired zero times.

Cut:
- Code: 117 chunks left out. I kept a chunk if it had a hint or sat in a path matching memo, share, acl, fileserver, auth, profile, rss or visib. Each is cut to 2,500 chars in the prompt.
- Issues and PRs: 250 in the db, 70 kept. 43 have no slice keyword in the title, 137 more rank below the cap of 70. Score is keyword in title, bug-ish issue or merged feat/fix PR, and comment count. Text is cut to 1,200 chars.

## LLM cost and time

First (real) run, from `.cache/llm_log.jsonl`: 62 calls, 0 cache hits, model haiku. Tokens in 6,274,518 and out 209,422. `tokens_in` counts cache reads, which is why it is about 100k per call: the CLI carries a large fixed context even with no tools. Cost field summed 2.7583 USD (notional, I run on the subscription). Stage wall time 478.8 s with 3 workers. The sum of the per-call wall times is 1,397.0 s.

Second run: 62 cache hits, 0 calls, 0.3 s, and the same 276 ingest facts. That is the idempotence check on the real data.

## Crawl facts

126 facts, no model, type `ui` (they were `live` before the D4 retag and are now `created_by='ingest'`; the crawl facts are told apart from model facts by having only `ui:` evidence). They come from 55 rules in `brain/livefacts.py` over the observation status codes, plus probes. Public-mode facts carry the plain subject, private-mode facts get "in private mode" appended, so the two modes never collide as conflicts. The evidence span is the request line, such as `GET /api/v1/memos/<id> as guest (pub) -> 401`.

## Conflicts

Doc claims versus the running app (rule: a ui observation beats docs, the winner is the crawl fact, the doc fact is marked conflicted):

1. C1 high: three pages say you can disable PUBLIC visibility in instance settings. No such control. Doc facts: `faq.mdx#can-i-disable-public-memos`, `usage/sharing.mdx#safe-sharing-habits`, `configuration/security.mdx#core-recommendations`.
2. C2 medium: getting-started says registration "remain[s] disabled". It is open and anonymous sign-up returns 200.
3. C3 high: the doc says share links sign attachment URLs for anonymous viewers. The share page asks for the file without `share_token` and gets 401.
4. C5 medium: "only you can read the memo" for PRIVATE, yet an admin can mint a share link and read it.
5. C6 low: doc says "Open image", the UI says "Share as image".

Detected: `private memo / visible_to / admin`. The crawl says no (admin gets 403 on the memo). A fileserver code chunk says yes: `if memo.Visibility == store.Private && user.ID != memo.CreatorID && user.Role != store.RoleAdmin {`. The ui fact wins by rule. I think both are true, the code line is about attachments and the extractor gave it the memo as subject. I left it as recorded.

My first conflict pass reported 41 rows, 35 of them free-text paraphrases of `expires_after` and `instance_mode_determined_by` (for example "expire_time if set" against "1d, 7d, 30d, or never"). I added `compare: false` to the four predicates whose object is free text. The belief order for intended behaviour is implemented but never fires, because `intended_behavior` is one of those four.

## Samples

| Fact | Confidence | Evidence |
|---|---|---|
| public memo, visible_to, guest: yes | 0.95 | `ui:R1:pub:guest:get_memo_public` "GET /api/v1/memos/<id> as guest (pub) -> 200" |
| share link, share_link_hides, surrounding parent memo | 0.7 | `doc:R1:usage/sharing.mdx#share-links` "It does not expose the surrounding parent memo, comments, or relation graph." |
| memo owner, role_can, update memo: yes | 0.85 | `code:R1:server/router/api/v1/memo_service.go@5938b80#...Update...` "Only the creator or admin can update the memo." |
| gated api method, requires_auth_for, private mode | 0.9 | `test:R1:server/router/api/v1/acl_config_test.go#TestAuthBootstrapClass` "expected %s to be gated on a private instance" |
| public memo, reported_issue, no ui option exists to disable public memos | 0.5 | `issue:#6023` "Can't find an option to disable public memos" |

## Masking

Share tokens and credential-looking JSON values are masked at read time by `brain/redact.py` before any prompt, span or printed row. Stored observation rows are untouched. Over all 1,106 text rows the masker makes 97 replacements in 80 rows, 79 of them in crawl observations. A few doc, issue and code hits may be placeholders and not real tokens. 35 evidence spans carry the `<share-token>` placeholder, none carries a raw one.

## Rough edges

- The extractor sometimes puts the wrong thing in subj, for example `anonymous public access` as the subject of `instance_mode_determined_by`. Normalising does not fix that.
- Some code spans are weak support, such as `if currentUser == nil {` for "list memo comments allows anonymous".
- No dedupe across paraphrased objects, so the same idea can sit in a few facts (11 for `instance_mode_determined_by`).
- Conflict detection only sees `single` and `keyed` predicates. Set-shaped facts never conflict by themselves.

Canonicalisation, which merged paraphrased facts after this extract, is in `canon_r1.md`. The counts above are the pre-canon numbers.
