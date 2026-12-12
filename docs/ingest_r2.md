# R2 ingest (M4a)

I ran the same deterministic stages as R1, parametrised by release, against Memos v0.31.0 and docs at `dotcom@47d9f262`. No LLM calls. Everything below is read back from `brain.db` and `data/raw/`.

Command: `python -m brain.cli build --release R2 --stage docs|code|tests|issues`, then `--stage live` (see `live_r2.md`) and `python -m brain.cli delta --from R1 --to R2` (see `delta_r1_r2.md`). `brain.db` was backed up to `brain.db.bak-20261212T082917Z` before the first R2 write.

## Counts

| Kind | R2 items | Notes |
|---|---|---|
| doc | 250 sections | 37 pages: 32 docs pages and 5 repo docs |
| code | 653 chunks | 66 files |
| test | 95 | 13 files |
| issue | 16 | created or closed 2026-07-26 to 2026-09-19 |
| pr | 40 | same window |
| ui | 254 | build-time crawl, see `live_r2.md` |
| screenshot | 77 | same |

1,385 Source nodes, 1,385 `text_fts` rows, 1,385 `source_version` rows for R2.

## Wall time per stage

docs 11.0 s (cached pages from M0 were reused after I checked every cached file against the git blob sha in the docs tree at the R2 commit: 21 of 21 matched), code 9.1 s, tests 1.6 s, issues 137.2 s (42 search calls with 2.5 s sleeps), live 194 s, delta 2 s.

## How R2 differs from R1

- **Slice map.** `config/slice.yaml` has an `R2:` block. R2 paths are the R1 list passed through a prefix rename map (`server/router/api/v1/` to `server/api/v1/`, `server/router/fileserver/` to `server/fileserver/`, docs `api/0-28/` to `api/latest/`, `GetMemoByShare` to `GetSharedMemo`), minus drops (`rss.go`, its test, the RSS doc page) plus additions (see below). R1 reads the old top-level lists and is untouched. `brain/slice.py` does the mapping both ways; `source_version` keys use the R1 name.
- **Code additions at R2:** `core/access/memo*.go`, `server/api/v1/{space_service*,memo_access,filter_access,ratelimit}.go`, `store/space.go`, the sqlite `memo_*` and `space*` files, `proto/api/v1/space_service.proto`, `proto/store/space.proto`. I did not add the mysql and postgres drivers. The RSS removal shows as the deleted path `server/router/rss/rss.go` in the delta (16 symbols removed from there).
- **Docs additions:** `usage/spaces`, `usage/inbox`, `operations/upgrade`, `configuration/deployment-configuration`, `integrations/api-access`, five `spaceservice` API pages. The API pages come from `api/latest/` because R1's 0-28 directory no longer exists at the R2 sha.
- **Repo docs** from the upstream clone at v0.31.0: `docs/design/multi-spaces.md`, `docs/design/api-abuse-controls.md`, `docs/adr/0003-space-uid-allocation-and-format.md`, `docs/glossary.md`, and `CHANGELOG.md` cut before the 0.30.0 heading. I added the changelog because three frozen locators point at it. They are ids like `doc:R2:docs/design/multi-spaces.md#core-model`.
- **Tests at R2:** the mapped R1 files plus `core/access/memo_test.go`, `space_service_test.go`, `server/api/v1/test/authz_test.go`, `store/test/memo_share_test.go`, `store/test/space_test.go`.
- **Issues and PRs.** Window search through `gh api -X GET search/issues` with an explicit `repo:usememos/memos`, one query for `created:` and one for `closed:` because they cannot be ORed. Keywords are the R1 ones plus `space`, `spaces`, `invitation`, `access mode`, `rate limit`. The search returned only 56 distinct items, so the cap of 200 was never reached; per-query counts are in `data/raw/issues_R2_queries.json`. Two of the PRs (#6068, #6101) already exist as R1 nodes, so they are stored as `pr:R2:#6068` and `pr:R2:#6101`; every other id is `issue:#N` or `pr:#N`.

## Locators

`brain/locators.py` matched a `code` locator only against `code:` ids. The frozen questions locate the maintainers' repo docs as `type: code` with a path like `docs/design/multi-spaces.md`, so those now also match `doc:<release>:<repo path>#...` ids. An issue or PR locator now also matches the release-prefixed ids. Both have tests. I did not touch the questions.

Measured over the frozen `eval/questions.yaml` with the locators that resolve to ids (the script scans every Source node in `brain.db`):

| Locator | Resolves |
|---|---|
| R2 doc | 30 of 30 |
| R2 code | 22 of 22 |
| R1 doc | 24 of 25 |
| R1 code | 24 of 28 |
| pr | 7 of 7 |
| issue | 0 of 1 |

I did not look into the R1 misses or the one issue, they are outside this pass. One cause I know of: some R1 doc locators use `content/docs/api/latest/...`, which is not in the R1 page list (R1 ingested `api/0-28`).

## Not done or rough

- Unchanged sources are not copied as a separate step. The R2 stages already write a node for every source, deterministically and for free, so a copy would only duplicate them. Instead the delta tags each R2 node with `attrs.delta` (`unchanged`, `changed` or `added`) and `attrs.r1_id` (the R1 twin). M4b can skip extraction for `unchanged` ones and reuse the R1 facts through that link.
- Issue search is title-based plus a body search for six keywords, as at R1. Nothing reads comment threads.
