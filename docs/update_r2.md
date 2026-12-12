# Incremental update R1 to R2 (M4b)

I updated the R1 knowledge to R2 with `python -m brain.cli update --to R2`, then rebuilt R2 from scratch once on a throwaway copy to see what the update saves and what it loses. Semantics are in decisions.md D8. Everything below is **measured** unless it says estimated; nothing here is estimated.

## What the update does

1. Delta check: classify R2 sources against R1 (`source_version`, D7) and tag each R2 node.
2. Unchanged twins: an R1 fact with evidence on a source whose R2 twin is unchanged gets an evidence row on the twin (same span). It stays valid.
3. Extract touched: the R1 selection rules, then only `changed` and `added` chunks, same prompt, validator, dedupe and batching, haiku only. ui facts come from the same deterministic rules over `ui:R2` observations.
4. Reconcile by normalised triple: same triple extends the fact, a new triple is a new R2 fact, an R1 fact left with no evidence at R2 is a candidate.
5. Canon over the (subject, predicate) groups that got a new fact, before retiring: a candidate that merges with a new fact is rescued. The rest end at R1 (`valid_to='R1'`, `status='retired'`, rows and evidence kept).
6. Conflicts for R2, confidence recomputed from the evidence that exists at R2.

If any model batch fails the run stops before step 4, so a rate limit cannot retire facts that still hold. A rerun reads the cache.

## Incremental vs full rebuild at R2

Incremental: `out/update_R2_cold.json` (sum of the first run's call log, `.cache/llm_log.jsonl` lines 741 on) and `out/update_R2_stats.json` (phase walls of the first run are copied into the cold file; the stats file itself was overwritten by a cached rerun). Full: `out/rebuild_R2_stats.json`, run once on a copy of `brain.db` with all fact tables emptied and an empty `BRAIN_LLM_CACHE_DIR`. Cost is the CLI's notional `total_cost_usd` (I run on the subscription).

| | Incremental | Full rebuild | Saving |
|---|---|---|---|
| LLM calls | 86 (78 extract + 8 canon) | 107 (97 + 10) | 19.6% |
| Tokens in | 8,742,723 | 10,828,290 | 19.3% |
| Tokens out | 332,879 | 387,743 | 14.2% |
| Cost, notional USD | 4.005 | 4.543 | 11.8% |
| Wall, seconds | 698.5 (extract 632.4, canon 65.9) | 837.0 (extract 764.8, canon 72.1) | 16.5% |
| Chunks sent | 496 of 716 selected | 716 | 30.7% |
| Facts valid at R2 | 617 (252 carried from R1, 365 new) | 544 | |

The saving is smaller than the chunk saving because 313 of the 653 code chunks and 158 of the 250 doc sections are new at R2, and the cost of a batch depends on the fixed CLI context (about 100k tokens in per call), not on how full it is. Rerun of the update: 0 calls, 86 cache hits, identical counts (checked twice).

## Counts

| | |
|---|---|
| Facts valid at R1 / at R2 | 357 / 617 |
| R1 facts kept alive by an unchanged twin only | 128 |
| R1 facts with re-extracted support at R2 | 54 |
| R1 facts kept only by R1 issues and PRs outside the R2 window | 70 |
| Extended by re-extraction on the first run (new evidence on an existing fact) | 45 |
| Twin evidence rows added | 160 rows on 150 facts |
| New facts at R2 | 365 |
| Retirement candidates | 111 |
| Rescued by canon | 6 |
| Retired | 105 |
| Canon groups touched / sent / classes merged / facts absorbed | 230 / 64 / 19 / 26 |
| Canon guard rejections | keyed_key_mismatch 6, polarity_or_number_mismatch 3 |
| Facts with >= 2 / >= 3 source types, R1 after update | 35 / 10 (unchanged from before) |
| Facts with >= 2 / >= 3 source types, R2 after update | 34 / 10 |
| Facts with >= 2 / >= 3 source types, R2 full rebuild | 32 / 11 |

The 70 issue-only facts are a choice, not a finding: R1 issues are not re-fetched at R2, so I count them as still there (D7). The full rebuild reads R2 sources only and cannot have them.

## Agreement with the full rebuild

`out/compare_R2.json`. Strict means the same normalised (subject, predicate, object) after canon. Lenient also counts a fact whose pre-merge phrasing (from `fact_merge`) matches.

| | Strict | Lenient |
|---|---|---|
| Incremental facts found in the full db (precision) | 212 / 617 = 0.344 | 223 / 617 = 0.361 |
| Full facts found in the incremental db (recall) | 212 / 544 = 0.390 | 228 / 544 = 0.419 |
| (subject, predicate) groups in common | 158 of 356 / 314 (0.444 / 0.503) | |

That is low, and I think it says more about the extractor than the update: two independent haiku runs over the same R2 text with different batches disagree on the phrasing of most facts, so exact-triple agreement understates semantic agreement. I did not measure semantic agreement; that needs a judge or hand labels. 394 facts exist only in the incremental db and 316 only in the full one. Causes below come from a rule on the evidence, not from reading each fact.

| # | Side | Fact (id) | Cause |
|---|---|---|---|
| 1 | incremental only | space placement, visible_to, memo owner: yes (694) | source changed at R2, batches differed so the model stated it differently |
| 2 | incremental only | disable public memos system setting, setting_controls, changing memo to public (213) | only evidence is an R1 issue outside the R2 window, the full build reads R2 only |
| 3 | incremental only | refresh token, expires_after, more than 29 days (67) | extracted at R1 from an unchanged test, the full R2 pass did not state it |
| 4 | incremental only | public memo link, reported_issue, requires authentication after enabling oidc sso (761) | changed source, different batching |
| 5 | incremental only | space audience memo in former space, visible_to, removed author: no (440) | changed source, different batching |
| 6 | full only | instance and space admin, role_can, edit another author's content: no (190) | new R2 source, phrased differently by the update |
| 7 | full only | sharing control, ui_control_exists_at, memo detail property rail: yes (174) | unchanged doc the R1 pass phrased differently or missed |
| 8 | full only | public memo, visible_to, permitted caller: yes (106) | the update has `guest: yes` for the same subject and predicate, a phrasing difference |
| 9 | full only | space memo, visible_to, active member of assigned space: yes (83) | the update has `active space member: yes`, a phrasing difference |
| 10 | full only | share link, expires_after, expires_ts timestamp (413) | free-text predicate, the update holds other readings of expiry |

## Retired facts

105 retired, 31 of them with a replacement on the same subject and predicate. Ten (R1 claim, why, replacement):

| Id | R1 claim | Why | Replaced by |
|---|---|---|---|
| 30 | public memo exposes_via user rss feed (0.99) | `doc:R1:integrations/rss.mdx#user-feed` removed | 398 rss feed not_present_in_release (docs, PR #6243) |
| 274 | private memo visible_to admin: no | `ui:R1:pub:admin:get_memo_private` changed, 403 then 200 | 113 admin: yes, now backed by `ui:R2:pub:admin:get_memo_private` |
| 275 | same, private mode | `ui:R1:priv:admin:get_memo_private` changed | 779 admin: yes (`ui:R2:priv:admin:get_memo_private`) |
| 370 | instance instance_mode_determined_by instance url | profile observation changed | 510 access setting initialized from instance url |
| 388 | share as image ui_control_exists_at share section: no | share image dialog observation changed | 387 share section: yes |
| 13 | instance mode determined by whether instance url is set | `faq.mdx#can-i-disable-public-memos` changed | 393 stored setting independent of instance url |
| 71 | comment default_value_of parent memo visibility | test removed | 516 private |
| 72 | reading a comment needs read access to parent | test removed | 136 commenting on a memo |
| 77 | attachment requires_auth_for private mode | fileserver test changed | 616, 670 |
| 88 | share link grants_access_to anonymous callers on private instance | `profile.go` chunk removed | 25, 79 |

The two cases I was asked to get right: admin reading another user's private memo is retired at R1 (274, 275) and the R2 fact is current (113 extended by the R2 observation, 779 new in private mode). RSS: 30 retired at R1, 398 says it is gone at R2.

## Ten new R2 facts (evidence ids)

| Id | Fact | Types | Evidence |
|---|---|---|---|
| 438 | memo visibility_levels space (0.99) | code, docs, test | `doc:R2:docs/design/multi-spaces.md#core-model`, `#participation-and-governance` |
| 399 | instance mode determined by access instance setting (0.95) | docs, test | `doc:R2:admin/instance-settings.mdx#access-policy`, `doc:R2:configuration/deployment-configuration.mdx#access-policy` |
| 618 | instance administrator role_can place memo without space membership: yes | code, test | `test:R2:store/test/space_test.go#TestSpaceMemoAccessDoesNotFlowAcrossC...`, `code:R2:store/db/sqlite/memo.go@411bfe9#validateSQLiteMemoCreate` |
| 426 | memo visibility visibility_levels space | code, docs | `doc:R2:docs/design/multi-spaces.md#api-shape`, `code:R2:store/memo.go@59311f3#const_block_L32` |
| 452 | memo can_create_share_link space: no | code, docs | `doc:R2:docs/design/multi-spaces.md#participation-and-governance`, `code:R2:server/api/v1/memo_share_service.go@bf3c5ea` |
| 466 | space memo visible_to active space member: yes | code, docs | `doc:R2:docs/design/multi-spaces.md#read-access-and-distribution`, `#security-invariants` |
| 541 | share link grants_access_to private memo | code, docs | `doc:R2:usage/sharing.mdx#share-links`, `code:R2:core/access/memo.go@a2a9a91` |
| 398 | rss feed not_present_in_release | docs, issue | `doc:R2:CHANGELOG.md#upgrade-notes`, `pr:#6243` |
| 779 | private memo in private mode visible_to admin: yes | ui | `ui:R2:priv:admin:get_memo_private` |
| 565 | public memo requires_auth_for reads without anonymous access | test | `test:R2:core/access/memo_test.go#TestCheckMemoReadMemoLocalAudiences` |

The full list with spans is in `out/update_R2_changes.json`.

## R2 conflicts

Detected over facts valid at R2 with evidence that exists at R2 (a fact retired at R1 against an R2 fact is a change, not a conflict). R1 keeps its 6 rows. R2 has 2:

1. Facts 15 and 380, `public / can_be_disabled_in`: `doc:R2:usage/sharing.mdx#safe-sharing-habits` still says "disable public memos entirely (Admin -> Instance Settings) if your instance is private", the app (`ui:R2:pub:guest:instance_setting_memo_related` and the admin settings pages) has no such control. Winner: ui.
2. Facts 113 and 405, `admin read private memos`: `doc:R2:admin/users-roles.mdx#instance-roles-and-space-roles` says "instance administration does not grant access to private or members-only content" (no), `ui:R2:pub:admin:get_memo_private` shows 200 (yes). Winner: ui. This needed a bridge between the `role_can` and `visible_to` phrasings of one claim (`conflicts.bridge_key`), on from R2; I left R1 alone so its rows stay identical. `doc:R2:CHANGELOG.md#upgrade-notes` says admins can now read private memos, so the docs also contradict each other; docs against docs is skipped by design (same source type).

Not recorded: docs saying `MEMOS_INSTANCE_URL` no longer changes access against a fresh R2 instance still starting public. M4a saw that at the crawl, but no R2 ui observation of it is stored, so I did not invent one.

## Staleness guard

`tests/test_staleness.py`, on a fixture update and on a copy of the real `brain.db`; all pass.

1. No current fact lacks evidence at its latest release: 0 violations (real db).
2. As of R1, no fact with `valid_from > R1` is returned and the 105 retired facts are returned as valid; as of R2, nothing with `valid_to <= R1`. Checked through `brain.facts` and the retrieve graph route.
3. Every retired fact has `valid_to='R1'` and at least one R1 evidence row: 0 violations.

## What went wrong on the way

- My first update run let a canon merge delete an R1 conflict row (C5). Found by the real-db test, fixed (earlier-release conflict rows now follow the survivor), `brain.db` restored from the pre-update backup and the update rerun from cache, 0 new calls. The overwritten stats file is why the cold numbers sit in `update_R2_cold.json`.
- Confidence is now computed from R2 evidence for facts that live on, so R1 queries see the new value (D8, TODO).
- Exact-triple agreement is a weak measure here, see above.
