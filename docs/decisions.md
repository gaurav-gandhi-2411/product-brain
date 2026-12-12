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

## D5. Question set v2 (Sat 12 Dec 2026)

I replaced the first question set. The first one (sha256 `9a42241e...71e7`, archived in `eval/archive/`) was written by an executor that could read the brain, so its gold answers could echo what the brain stored. The second set was written by a separate executor that read only the upstream clone, the docs repo, GitHub and its own running containers, never `brain.db` or `data/`. It has 67 questions in seven kinds. Gold evidence is given as raw locators (doc path and heading, code path and symbol, PR or issue number, or an observed request and status on a container), not brain ids, so the brain cannot grade itself.

I then leak-checked the 20 `live` questions against `brain.db`. The first draft failed: the R1 build-time crawl had already scripted the share lifecycle, so 4 of 5 R1-only live questions were answerable from stored rows. The author revised the set twice. Final check on the 12 R1-side live questions (read-only queries over `brain.db`, run by a separate verifier): reader reading 2 not answerable, 6 partial, 4 answerable (tally 5.0 of the 7 required); strict reading 3 not, 8 partial, 1 answerable (tally 7.0 of 7). I count the strict reading as meeting the target and the reader reading as missing it, and I will say both in the design doc. The revisions targeted coverage gaps by design, so live-kind scores measure the live route on behaviours the build did not capture. The 8 R2-scoped live questions get the same check once R2 is built.

Frozen: `eval/FROZEN` = `ab3529b89b13840b26add7b7dae17af28247ef4af7430668be7c294394452781` (sha256 over LF-normalised `eval/questions.yaml`).

Split: `eval/split.yaml` (committed before any tuning, `random.Random(42)`, stratified by kind, 39 dev / 28 test). Prompts and heuristics are tuned on dev outputs only; I do not read test outputs until the final M6 run.

## D6. Triage set v2 (Sat 12 Dec 2026)

I rebuilt the frozen triage set. The first one (sha256 `7367b712f9f3470701fde7c1296700c4ac06b38db4c9e7c28962d7c445db1561`, archived as `eval/archive/bugs_v1.json`) had 13 bugs and one regression, which was off the visibility slice, so it could not test regression detection: never answering "regression" scored 12 of 13. The second set has 21 bugs with 3 regressions, 3 duplicates, 4 expected and 11 bugs that were already broken at R1. The label `fix_not_regression` became `bug_not_regression` and each such item has a one-line reason. The three regressions are each reproduced on running containers (`eval/bug_repro/`): #6419 and #6399 differ between R1 and R2, and #6603 (MariaDB migration) appears only in 26.11.1, so R1 and R2 both work. None is in the visibility slice; I found no user-reported, maintainer-fixed regression there. The README says so.

Frozen: `eval/FROZEN_BUGS` = `c1ac51e8e170a728dfbf04191a74a1673cb4ff99a47d8958fc0615e58d598de6` (sha256 over LF-normalised `eval/bugs.json`).

## D7. Source versioning (Sat 12 Dec 2026)

Node ids carry the release (`doc:R1:...`, `code:R1:...`), so the same page or function at R2 is a different node and I had no way to say "unchanged". I added `source_version(source_key, release, node_id, content_hash)`, written by `add_source`, so every ingest stage fills it and `clear_kind` removes it.

The key is the identity without the release: `doc:<page>#<heading slug>`, `code:<path>#<symbol>`, `test:<path>#<name>`, `ui:<mode>:<actor>:<label>` for observations, `shot:<mode>:<role>:<name>` for screenshots, `issue:#N` and `pr:#N`. Paths use their R1 name, so `server/api/v1/memo_service.go` at R2 keys as `server/router/api/v1/memo_service.go` (the rename map is in `config/slice.yaml` under `R2.renames`). New R2 paths key as themselves. The hash is sha256 of the whitespace-normalised text. For `ui` and `screenshot` I also replace relative times ("14 minutes ago"), ISO timestamps, memo, attachment and share ids first, because the R1 `image.dom_hash` values moved between runs for exactly that reason and the ids are random per container. Observations are also compared without any whitespace and only on their first 240 characters: R1 printed JSON with spaces after commas and R2 without, and the stored excerpt is cut at 300 raw characters, so the two would otherwise differ in where they end. I left the R1 `image.dom_hash` values alone; new rows use the normalised hash. For issues the "state at R1" label is neutralised so the release name alone does not count as a change.

R1 was backfilled from the existing nodes with `brain backfill-versions --release R1`: 1,106 rows, one per source, and a second run changes nothing. Issue and PR ids stay `issue:#N` when the item is new at R2. When an R1 node with that number exists I use `issue:R2:#N` instead, because the number alone would overwrite the R1 node and its state.

## D8. What an incremental update means (Sat 12 Dec 2026)

A fact holds at a release when at least one of its evidence sources exists there. `fact.valid_to` is now the **last release the fact holds**, so retired at R1 means valid_to = R1 and the fact still answers R1 questions. Before this nothing wrote valid_to, and `release_ok` read it as exclusive; I changed it to inclusive and fixed the three tests that assumed the old reading.

- An R2 source with an R1 twin that did not change keeps the R1 fact alive: I add an evidence row on the twin, same span. A changed or removed source gives no support. R1 issues and PRs the R2 window did not fetch again count as still there (D7), so facts resting only on them stay.
- Changed and added R2 sources go through the R1 selection, prompt, validator and dedupe. A triple that equals a fact valid at R2 extends it, any other triple is new at R2, and an R1 fact left with no evidence at R2 is a retirement candidate. The ui facts come from the same deterministic rules as at R1, run over the R2 observations, and are reconciled the same way.
- Canon runs over the (subject, predicate) groups that got a new fact, across all facts valid at R2, before anything is retired. A candidate that canon folds together with a new fact has support again and is rescued; the rest get valid_to = R1 and status retired. Rows and evidence are never deleted.
- Re-extracting a paraphrase that canon already folded into a fact must not add it again, so matching also looks at the member objects stored in `fact_merge`. That is what makes a rerun a no-op.
- Conflicts carry a release (`conflict.release`, old rows are R1). Detection runs over facts valid at that release and counts only evidence that exists at that release, so a fact retired at R1 against a new R2 fact is a change and never a conflict. Fact status is one value, so only the newest release writes it.
- Confidence is recomputed from the distinct source types of the evidence at the newest release. That overwrites the R1 value on facts that live on; I do not keep a per-release confidence. TODO if R1 queries need the old numbers.
