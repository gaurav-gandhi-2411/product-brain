# Triage v3 on the held-out 8: why no rule fired

Source: the stored v3 run (out/triage3_holdout.json, no new runs) and a read-only pass over
brain.db with v3's own functions (`brain.triage3._topic`, `_sides`, `load_facts`). Scores are the
numbers each rule compares against its fixed threshold: MIN_TOPIC 3 (regression, expected),
MIN_DUP_TOPIC 4 (duplicate), SIDE_MIN 2 and OBJ_MARGIN 1 for the object side. Scores are recomputed
from the stored claims against the current brain.db (722 facts outside the live ones); the stored
traces only say "no rule fired" and did not keep scores.

Scope of the "is the entity in the brain" check: substring search over fact subjects and objects
for mcp, emoji, postgres, migration, upload, stream, memory, i18n, translat, popover, locale, pdf,
sso, oidc, storage, editor, remove, link. Zero hits for mcp, emoji, postgres, migration, upload,
stream, memory, i18n, translat, popover, locale, pdf. Other shapes (synonyms I did not think of)
could exist; this is a sweep of those strings, not proof of absence.

Honest note: these 8 bugs were seen once by v3 and the result is published. Anything built from
this diagnosis is evaluated knowing that.

## Per bug

### hold-01 #6316 (reference regression, v3 bug_not_regression)
- Claim: subject "memo attachment deletion", predicate "removing an attachment from a memo".
  Endpoint DELETE /api/v1/attachments/{id} as alice, expected 200.
- Facts looked up: best topic score 2 (fact 121 `attachment creator | role_can | remove memo
  attachment: yes`, valid R1..R1; fact 462 `attachment removal | attachment_access_rule | owner or
  administrator only`, valid R2). 63 facts share a subject stem with the claim, none reaches 3.
- Regression static: fact 121 is on topic at 2 (needs 3) and leans neither way (objE 1, objA 1,
  needs 2 and margin 1); no R2 successor with the same subject and predicate exists.
- Regression live: the gate said reproducible, but the pair produced 0 facts. Stored error:
  `docker run ... pbi-tri6316-2 -p 5302:5230 neosmemo/memos:0.31.0` exited 125. Cause of the exit
  was not determined (not re-run). Separately, the reported bug is a button missing in the editor
  UI on main, so a DELETE on the API would very probably answer the same at both releases.
- Expected: best topic 2 (fact 462), needs 3, object leans to neither side (0 and 0).
- Duplicate: best topic 1 against 4.
- Root cause: live repro not available (docker failure, and the behaviour is UI-only). Weak label
  (main-branch only regression, per the holdout README).

### hold-02 #6119 (regression, v3 bug_not_regression)
- Claim: subject "memo editor emoji paste", no endpoint.
- Facts: 1 fact shares a subject stem (242, memo editor visibility selector), topic 1.
- Regression static 1 of 3, expected 0 of 3, duplicate 0 of 4. Gate said not reproducible (needs
  an emoji picker in a browser).
- Root cause: no relevant fact in the brain (nothing about the editor input, emoji or paste). Weak
  label (regression against v0.29.1, not R1).

### hold-03 #6370 (expected, v3 bug_not_regression)
- Claim: Postgres 15 migration `rename_shortcuts_to_memo_views` fails on v0.31.
- Facts: 2 subject matches (170, 714, "valid session"), topic 1, from the word "valid". No fact
  mentions postgres or migrations.
- Static regression 1/3, expected 0/3 (best fact 474 scores topic 0), duplicate 0/4. Gate not
  reproducible.
- Root cause: no relevant fact in the brain. The label rests on a maintainer comment in the issue
  itself, which v3 excludes by design, so only a doc fact could fire the expected rule.

### hold-04 #6342 (expected, v3 bug_not_regression)
- Claim: first-time SSO sign-in should link to the existing same-username account.
- Facts: 99 subject matches, mostly via the stem "link" (share link facts). Best topic 3 (fact 761
  `public memo link | reported_issue | requires authentication after enabling oidc sso`, R2).
- Duplicate: topic 3 against 4, object shares 0 of the needed 2 reported-side stems. Expected: best
  topic 2 against 3, objA 0. Static regression: best 2 against 3 (fact 385, share link, wrong
  topic). Gate not reproducible (needs an external IdP).
- Root cause: no relevant fact in the brain (nothing on account linking or provisioning; the only
  OIDC facts are about public share links). The score of 3 is a word collision on "link".

### hold-05 #6407 (expected, v3 bug_not_regression)
- Claim: deployment-managed storage JSON, `type` field fails to decode.
- Facts: 78 subject matches. Best topic 6 (fact 411 `deployment-managed access json file |
  setting_controls | instance mode`, doc, R2). So the entity "deployment-managed json file" does
  match, topic passes MIN_TOPIC, but the object ("instance mode") shares 0 stems with either side.
- Expected: topic 6 passes, side test fails (objA 0, needs 2). Static regression 2 of 3. Duplicate
  2 of 4. Gate not reproducible (needs a custom config file at startup).
- Root cause: no relevant fact in the brain. The brain has the access file, not the storage file;
  an alias would match them and be wrong.

### hold-06 #6689 (bug_not_regression, v3 correct by default)
- Claim: visibility popover translation placeholder `{{space}}` not interpolated.
- Facts: 114 subject matches (visibility, space), best topic 2. No fact on i18n, popover or
  translation. Expected best 2 against 3 (objE 1, objA 0). Live pair ran, 13 facts, claim had no
  endpoint so the live rule could not decide.
- Root cause: no relevant fact in the brain (UI string). Label is right only by default.

### hold-07 #6283 (bug_not_regression, correct by default)
- Claim: large upload buffered in memory.
- Facts: 66 subject matches, best topic 3 (fact 518, S3 file route), objects share 0 stems with
  either side. Expected best 3 of 3 but objA 0. Gate not reproducible (1 GB upload, memory).
- Root cause: no relevant fact in the brain (nothing on upload, streaming or memory); the topic 3
  comes from "attachment", "file" and "instead". Right by default.

### hold-08 #6139 (bug_not_regression, correct by default)
- Claim: `memo_get_memo` MCP tool fails for memos with attachments, endpoint GET
  /api/v1/memos/{id}.
- Facts: 56 subject matches via "attachment", best topic 1. No MCP fact. Live pair ran, 7 facts;
  the REST endpoint answered the same at both releases, and the bug is in the MCP tool, not that
  endpoint.
- Root cause: no relevant fact in the brain, and the endpoint chosen is not where the bug is
  (endpoint template does not reach the MCP route). Right by default.

## Root cause counts (primary cause per bug)

| root cause | bugs | n |
|---|---|---|
| no relevant fact in the brain | hold-02, 03, 04, 05, 06, 07, 08 | 7 |
| no live-reproducible behaviour (UI-only bug, plus a docker failure in the pair) | hold-01 | 1 |
| entity matching miss | none | 0 |
| endpoint template conflation | none as primary (hold-08 secondary) | 0 |

Secondary: weak label on hold-01 and hold-02 (the two regressions); the three `expected` labels
(03, 04, 05) rest on maintainer text in the issue itself, which v3 excludes, so the brain would need
doc facts about the behaviour; hold-08 chose an endpoint that is not where the bug is.

## Decision on v3.1

The dominant cause is not entity matching. Where a fact exists it is on a different thing, and
alias or fuzzy matching would only raise word-collision matches (hold-04 "link", hold-05 "deployment
managed file"). No v3.1 matcher was built and nothing was re-run. What would be needed: facts for
the held-out areas (editor input, postgres/migrations, SSO account linking, deployment storage
config, i18n strings, upload path, MCP tools), which means ingesting more of the docs and code than
the visibility, sharing and spaces slice the brain covers; that is a coverage change to the brain,
not a change to the triager, and it would again have to be evaluated on new unseen bugs.
