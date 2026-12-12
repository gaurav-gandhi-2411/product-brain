# R1 fact canonicalisation (M1c-2)

I wanted facts to join evidence across source types, so a graph hit can say "docs, code and the running app agree" and not just return one source's phrasing. Command: `python -m brain.cli build --release R1 --stage facts`, which runs extract (model facts, then crawl facts), then `canon`, then `conflicts`. The order matters: extract clears every ingest fact of the release, and conflicts rebuilds its rows from the surviving fact ids.

## What canon does

1. Closed entity vocabulary: `config/entities.yaml` now has 55 canonical entities (21 before) with deterministic aliases. A subject that maps to nothing stays as written. The `in private mode` suffix of crawl facts is kept and the base is mapped. The predicate vocabulary is unchanged, I added none.
2. Exact duplicates after normalisation are merged without the model (11 here).
3. Facts are grouped by (entity, predicate). Groups with at least two facts go to haiku, 8 groups per call, 3 workers, disk cache. The model returns equivalence classes of fact ids plus a canonical object phrase.
4. Guards run after the call and reject, never repair: every id exactly once (else the whole group is dropped), polarity word or number set must be identical inside a class, yes/no values must match, a keyed object's key must overlap its neighbours, and the canonical phrase may not change polarity or numbers. Rejected classes stay unmerged and are counted.
5. A merge keeps the lowest id, writes the canonical object, unions the evidence (deduplicated), recomputes confidence over the distinct source types of the union, marks it `conflicted` if any member was, and keeps `created_by='ingest'`. Absorbed ids go to `fact_merge(old_id, new_id, class_note)`, where `class_note` is JSON with every member's original object. A second table, `canon_group`, remembers which groups already went through the model so a standalone rerun does not ask again.

## Before and after (R1, `brain.db`)

| | Facts | Types >= 2 | Types >= 3 |
|---|---|---|---|
| Old db before this task (406 facts) | 406 | 18 | 7 |
| Re-extracted with the 55-entity map, before canon | 383 | 21 | 7 |
| After exact merges | 372 | 26 | 9 |
| After the model merges (end of canon) | 352 | 34 | 10 |
| After conflicts imports their 5 doc-vs-app pairs | 357 | 35 | 10 |

The brief said the starting count was 0 for both columns. I measured 18 and 7 on the old db (copy `brain.db.bak-20261212T033630Z`, same numbers with `ui` and `live` counted as one type), because the first extract already unions evidence when two sources give the same normalised triple. So the gain from this task is 7 to 10 facts with three types, not 0 to 10.

**I did not reach the target of 15 facts with three or more types. I got 10 and I did not force merges to get there.**

Merges: 15 model classes absorbed 20 facts, 11 exact duplicates, 0 guard rejections in the final run. The first run (8 calls) had 2 rejections, `keyed_key_mismatch` 1 and `canonical_changes_polarity_or_number` 1. Conflict rows: 6 (5 doc-vs-app, 1 detected), as before.

Unmapped subjects after normalising: 63 distinct subjects covering 64 facts (of 372 at that point). Nothing repeats more than twice (`non-public memo` x2), so there was no frequent alias left to add. The top of the list is single facts such as `memos web ui`, `user avatar`, `create memo`, `valid session`, `r2 storage file`, `image download`. I left `non-public memo` unmapped on purpose, it can mean private or protected.

## LLM calls and cost

From `.cache/llm_log.jsonl`, haiku, nothing else:

| Run | Calls | Cache hits | Tokens in / out | Cost field | Stage wall |
|---|---|---|---|---|---|
| First canon, before I added viewer aliases | 8 | 0 | 796,388 / 19,019 | 0.1041 USD | 60.0 s |
| Second canon (ids changed, so a full re-ask) | 8 | 0 | 796,342 / 18,008 | 0.0649 USD | 57.3 s |
| Rerun of `--stage facts` | 0 | 8 | 0 / 0 | 0 | 0.1 s |
| Standalone `--stage canon` after conflicts | 1 | 0 | 99,143 / 1,498 | 0.0077 USD | 15.9 s |

Totals for 17 real calls: 1,691,873 tokens in, 38,525 out, 0.1767 USD notional (subscription), 327.9 s summed call time. `tokens_in` includes cache reads, like in `facts_r1.md`.

## Spot check

`random.Random(42).sample` over the 26 facts that absorbed at least one other (11 exact, 15 model), final db, 15 shown. My verdict is by reading the original objects, not by a model.

| # | Subject, predicate | Originals merged | Canonical | Verdict |
|---|---|---|---|---|
| 1 | share link, expires_after | expire_time if set, otherwise never / never, when expires_ts is nil / never, when no expire time is set | never, when no expire time is set | correct |
| 2 | rss feed, rss_available_when | memos_instance_url is set / instance url configured / instance url is set | instance url is set | correct |
| 3 | private mode, instance_mode_determined_by | memos_instance_url left empty / missing instance url | instance url unset (empty or missing) | correct |
| 4 | attachment, attachment_access_rule | follows memo visibility check / visibility derived from attached memos | follows memo visibility check | correct, a loose paraphrase |
| 5 | share link, share_link_exposes | selected memo / memo | memo | correct |
| 6 | public memo, requires_auth_for | reading public memo in private mode / viewing when instance is in private mode | reading public memo in private mode | correct |
| 7 | share link, expires_after | share link expiry reached / expired | share link has expired | correct |
| 8 | instance mode, instance_mode_determined_by | memos_instance_url set or empty / ... being set / instance_url set (public), unset (private) / whether an instanceurl is configured / ... is set | whether instance url is set | correct, but "set or empty" is vague |
| 9 | share link, share_link_exposes | reaction / its reactions | reaction | correct |
| 10 | share link, expires_after | defined expiry time / defined expiry timestamp | defined expiry timestamp | correct |
| 11 | attachment of private memo, reported_issue | reachable by direct url although memo is private / accessible to non-authenticated users via direct url | reachable by direct url although memo is private | correct |
| 12 | share link, share_link_hides | relation graph / relations | relations | correct |
| 13 | share link, expires_after | never, 1 day, 7 days, or 30 days / 1d, 7d, 30d, or never | never, 1 day, 7 days, or 30 days | correct |
| 14 | rss feed, rss_available_when | profile allows anonymous access / profile allows anonymous | profile allows anonymous access | correct |
| 15 | share link, share_link_hides | surrounding parent memo / parent memo | parent memo | correct |

15 of 15 correct on this sample, so I did not tighten the prompt or rerun. Two things temper that:

- The sample drawn from the first run (before the alias tweak shifted ids) had one incorrect merge: `its attachments` with `attachment of the shared memo when share_token is sent` became `attachments of the shared memo`, which drops the condition that matters (without the token the file returns 401). It is not in the final db because the reshuffled groups did not repeat it, but the guards would not have caught it. That is 1 of 15 on the first sample, 0 of 15 on the second.
- Reading all 26 merges, not only the sample, #8 is the loosest one I would keep.

## Failure modes

- A condition dropped from the canonical phrase (the share_token case above). The guards check polarity and numbers, not qualifiers like "when ...".
- Paraphrase merges are cheap and safe, semantic ones are not. The model correctly kept apart `instance url is set` and `public mode` as the condition for the RSS feed, even though in this app they mean the same thing. Joining them needs a fact that says so.
- Keyed facts rarely merge. `guest: yes` and `admin: yes` are different facts, and the crawl produced many keyed facts with an audience no document states in the same shape.
- Running `canon` alone after `conflicts` is not a no-op: conflicts adds 5 doc-vs-app pairs that join existing groups, so 4 groups are new and one call and one merge happen. Rerunning the whole `--stage facts` is a no-op (0 calls, 8 cache hits, same 352 facts).

## What blocks 15

Groups with evidence in at least two types but several distinct facts, from the final db, that a stronger map could join:

- `rss feed / rss_available_when`: `instance url is set` (docs, ui), `public mode` (docs, test), `profile allows anonymous access` (code). One fact with three types if the map knew public mode is determined by the instance url.
- `share link / expires_after`: 8 facts over code, docs and test, mostly different readings (the option list, "expiry reached", "defined expiry timestamp"). Mostly distinct, not paraphrases.
- `public memo / visible_to`: `guest: yes` (four types) next to `anyone: yes` (code), which I did not alias because "anyone" also covers signed-in users.
- `share link / grants_access_to` and `share_link_exposes`: four types across 10 and 6 facts, with objects at different levels (`memo`, `read-only access to memo`, `shared memo endpoint`).

What I would do next: an object-level vocabulary for the frequent keyed objects (audiences and actions) so keyed facts join without the model, a cross-predicate join (`endpoint_allows_anonymous`, `visible_to` and `role_can` often say the same thing about the same route), and an extraction prompt that asks for the crawl-style audience form on doc and code chunks, because I suspect many `ui` facts stand alone only because no doc or code fact has the same shape (not measured). I would measure each step with the same two counts, not with the spot check alone.
