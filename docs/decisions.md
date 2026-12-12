# Decisions

Running log. Newest entries go at the bottom of each section.

## D1. Product, slice and releases (M0, Fri 11 Dec 2026)

I'm using Memos, the slice is **memo visibility and sharing**, and the two releases are **0.30.0 (R1)** and **0.31.0 (R2)**.

| | R1 | R2 |
|---|---|---|
| Tag | `v0.30.0` (released 2026-07-26) | `v0.31.0` (released 2026-09-19) |
| Image | `neosmemo/memos:0.30.0`, 95 MB | `neosmemo/memos:0.31.0`, 105 MB |
| Build commit reported by `/api/v1/instance/profile` | `2036c1ff` | `2b2192d4` |
| Docs snapshot | `usememos/dotcom@4b5df508` (2026-07-26, "document Memos 0.30.0 release") | `usememos/dotcom@47d9f262` (2026-09-18) |

I picked this pair over 0.31.0 → 26.10.0 and 26.10.0 → 26.11.0 because the 0.30 → 0.31 window is where the visibility model itself changes (spaces). The 0.31 → 26.10 window I skimmed (PR titles only) is mostly editor, API renaming and Echo-to-net/http work. The 0.30 → 0.31 pair is also the one with the strongest live difference I can show in a screen recording.

### Gate evidence

All four gates from the spec passed on the first slice, so I did not fall back to tags or roles.

**(a) Both images run.** I pulled both and started each on a clean data dir. Both answered `/healthz` with "Service ready" and returned a profile from `/api/v1/instance/profile`. R2's profile has a new `accessMode` field that R1's lacks (`INSTANCE_ACCESS_MODE_PRIVATE`). `GET /api/v1/spaces` returns 404 on R1 and 401 on R2, so the spaces API exists only in R2. Measured 2026-12-11, containers removed afterwards.

**(b) At least three behaviour changes in the slice between R1 and R2.** Seven candidates from merged PRs in the window; the first five are the ones I'm counting:

1. #6228 *multi-space memo collaboration*, with a new `core/access/memo.go` and `docs/design/multi-spaces.md` in R2. Who can read a memo now depends on space membership as well as PRIVATE/PROTECTED/PUBLIC.
2. #6285 *support moving memos between spaces*. A memo's audience can change without a visibility edit.
3. #6243 *remove RSS feed support*. `server/router/rss/` is deleted in R2. The R1 docs page `integrations/rss` says public memos are exposed over RSS in public mode.
4. #6225 *persist access mode independently of URL*. R1 docs tie public mode to `MEMOS_INSTANCE_URL`; R2 stores it as a setting and reports it in the profile. This is a candidate doc-versus-app conflict, to be checked live in M1.
5. #6155 *keep share token on shared-memo attachment thumbnails*. A share link fix for attachments.
6. #6210 *proxy S3 attachments through authenticated routes* (attachment access).
7. #6232 / #6266 space invitations, consent-based and delivered to the inbox.

Code diff `v0.30.0..v0.31.0`: 1,113 changed paths in total. In the slice: 32 added files under `store/` for the space tables and the 0.31 migrations across the three drivers (`store/db/{sqlite,mysql,postgres}/space*.go`, `store/migration/*/0.31/*`), `store/memo_share.go` changed, `server/auth/authenticator.go` changed, and `server/router/api/v1/` **moved** to `server/api/v1/`. Source: `git diff --name-status v0.30.0 v0.31.0` in `D:\ml-projects\_upstream\memos`.

**(c) At least 10 real closed bug issues touching the slice.** A keyword search through the GitHub search API (`repo:usememos/memos is:issue is:closed` plus visibility, private, protected, public, share, shared, sharing, guest, unlisted) returned 455 unique closed issues. 159 of them are bug-labelled or titled "bug". 48 of those have one of visib, share, protected, private, public, guest, unlisted, access or permission in the title (a stricter `label:bug` query with six of those words gave 40 when re-run independently, and a few hits such as #5677 are keyword false positives). Examples, for example #5471 "guest can not see public comments", #5443 "Getting public memos results in authorization required", #3454 "Private memos attached images are accessible to non-authenticated users via direct URL", #5622 "Visibility selection in the submission form becomes Private after the post". That is far over 10.

The caveat is age. Bug labels were used much less in 2026: only 2 bug-labelled closed issues from 2026-04-01 on, none after R1. The recent in-window reports (#6573, #6575, #6515) are unlabelled or titled "bug:". For the triager in M3 I'll freeze a mix, and I will say in the doc that older bugs predate R1, so "regression against R1" is judged against R1's facts, not against the version the reporter used.

**(d) Docs exist for the slice at R1.** At `dotcom@4b5df508` there are 48 narrative pages outside `api/`, plus per-version API pages. The ones that matter: `usage/index` and `usage/memos` (visibility), `usage/sharing` (share links, image exports), `configuration/security`, `faq` ("Can I disable public memos?"), `integrations/rss`, `getting-started`, and `api/0-28/memoservice/*MemoShare*`. Between 1 and 13 slice-keyword lines per page.

A note on the first issue query I ran: `gh issue list --search "a OR b OR c"` silently dropped the repo scope and returned 400 issues from unrelated projects. I caught it from the labels (Ada compiler, Android scopes). The numbers above come from the second query, `gh api search/issues` with an explicit `repo:` qualifier.

## D2. Deviations from the spec so far

- **Upstream clone is blobless and depth 1, with tags fetched at depth 1**, not a sparse checkout. A hook in my environment blocks non-shallow clones. Blobs are fetched on demand for only the paths I read. Cost: 141 KB right after cloning, 1.6 MB after fetching both tags.
- **Tesseract is not installed.** The spec makes OCR conditional on the DOM text being insufficient. Memos is a DOM-rendered app, so I expect not to need it. I'll install it only if M1 shows otherwise.
- **Screenshot size rule.** `.gitignore` cannot filter by size, so full-size captures go to `data/shots_full/` (ignored) and only the small curated ones go to `out/screens/`.
- **Code ingester must follow renames.** `server/router/api/v1/` became `server/api/v1/` between the releases. Both ingest and the M4 delta use `git diff -M`, and a path is keyed by its release-local name.

## D3. Tooling facts measured in M0

- `claude -p --model haiku` returns in about 9 s for a one-word reply, sonnet about 11 s. That is mostly fixed start-up cost, so extraction is batched per source chunk and nothing is called per fact.
- `qwen2.5:7b` via Ollama answered a one-word prompt in 5.3 s (includes load).
- Python 3.12.12 in `.venv`, Playwright 1.66.0. Chromium headless shell v1259 downloaded (126 MB, in the shared Playwright cache).
- Docker 29.6.1. Docker Desktop was stopped at the start; I started it.

## D4. Source types: live is for query time, ui is the build-time crawl (Sat 12 Dec 2026)

Everything `brain build --stage live` produces is evidence of type `ui`: the HTTP and browser observations (`ui:R<n>:<mode>:<actor>:<label>`) and the screenshots. The kind `live_observation`, the id prefix `live:` and `created_by='live'` are reserved for what an investigation does at query time (M2c, M5), and `created_by='correction'` for corrections. Crawl-derived facts are `created_by='ingest'`.

| Type | Base confidence | Belief order for what the app does |
|---|---|---|
| live (query time) | 0.95 | 1 |
| ui (build-time crawl) | 0.95 | 2 |
| test | 0.90 | 3 |
| code | 0.85 | 4 |
| docs | 0.70 | 5 |
| issue | 0.50 | 6 |

A fresh query-time observation beats an older crawl, and a crawl beats the tests. I moved the 244 R1 observations and their 126 facts with `brain retag --release R1`, which is idempotent and backs up `brain.db` first. One id collided with a screenshot (`rss_explore`), so the HTTP observation carries a `~http` suffix.
