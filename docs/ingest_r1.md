# R1 ingest (M1a)

I ran `brain build --release R1 --stage all` against Memos v0.30.0 and docs at `dotcom@4b5df508`. No LLM, no browser. Everything below is measured from `brain.db`.

## Counts

| Kind | Items | Notes |
|---|---|---|
| doc | 97 sections | 23 pages, split on headings |
| code | 382 chunks | 46 files |
| test | 47 | one per `Test...` function, 9 files |
| issue | 145 | all closed by the cutoff; 75 bug-ish by label or title |
| pr | 105 | 96 merged |

Total 776 Source nodes and 776 rows in `text_fts`. Two Release nodes (R1, R2). `brain.db` is 1.8 MB.

## Wall time per stage

Cold run, first time through: docs 14.2 s (one `gh api` call per page), code 14.4 s (blob fetches from the blobless clone), tests 3.0 s, issues 89.5 s (the search API is rate limited, so I sleep 2.5 s between calls). A warm rerun takes under a second per stage because raw files are cached in `data/raw/`.

## Where visibility lives at R1

- Per-memo checks: `server/router/api/v1/memo_service.go` (GetMemo around line 55, ListMemos filter around line 219), `memo_service_comments.go`, `memo_attachment_service.go`, `reaction_service.go`, `attachment_service.go`.
- Share tokens: `memo_share_service.go` (`GetSharedMemo`, `getActiveMemoShare`, `isMemoShareExpired`). The file server has its own expiry check in `fileserver.go`, so there are two copies of that rule.
- Public versus private instance: there is no setting at R1. `internal/profile/profile.go` `AllowAnonymous()` is true when `InstanceURL` is set. `acl_config.go` lists the public methods and `authz.go` applies the rule. `fileserver.go` repeats it for attachments and avatars.
- RSS only returns `store.Public` memos (`rss.go`).

`internal/profile/profile.go` is not in the slice yet. I only found it after the first pass, so M1b should add it.

## What I cut

- mysql and postgres drivers under `store/db/`. They duplicate the sqlite memo code. I only ingest sqlite.
- `user_service*.go` is partial: converters, settings, stats and the main file. The rest does not mention visibility.
- Web is a hand-picked list of 11 files (visibility selector and icon, share panel, share image dialog, memo detail and explore pages, permission denied page, instance context). I picked them by file name, not by grepping all of `web/src`. A full grep over the blobless clone was too slow.
- Issues come from title search for all keywords, plus a body search for four of them. Ranking is local: bug-ish title or label, closed, merged, comment count. Comment count stands in for maintainer discussion. I did not fetch comment threads.
- Docs: 23 pages. The API pages are the 0-28 set, the latest at that sha.
- A few things stay approximate: Go chunks are regex-based, so a `const (` block gets a line-based name, and the test summaries keep at most 60 assertion lines each.

## Tests

`pytest` runs the cache and backoff tests with a fake runner, and an ingest smoke test that builds into a temp db twice and checks the counts do not change. The smoke test skips when `data/raw/issues_R1.jsonl` is missing.
