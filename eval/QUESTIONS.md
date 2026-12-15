# Evaluation questions, version 2 (draft)

Slice: Memos memo visibility and sharing. R1 is Memos 0.30.0, R2 is Memos 0.31.0.
The set is `eval/questions.yaml`. It is a draft until the owner freezes it.

## Why the first set was replaced

The first set was written with access to the brain, so its gold could echo what the brain stored.
That makes a pass on it weak evidence. The owner asked for an independent rewrite. The first set is
archived untouched in `eval/archive/` (questions_v1.yaml and its siblings). Its sha256 was
9a42241e4bd9d23f563f31dd551506829a5ecd3cfb5074747185db69d1d071e7. I never opened it.

## How I wrote it

I read raw sources and ran containers, nothing else. For each question I wrote the gold from what
I read or saw, then recorded the source as a locator. I ran four containers
(`pbq-r1-pub`, `pbq-r1-priv`, `pbq-r2-pub`, `pbq-r2-priv`) and drove them with the scripts in
`eval/author_probes/`. Their masked logs sit next to the scripts as `observations_*.json`.
I found the conflicts by reading docs against containers and code, not by inventing them.

## Independence declaration

Read:

- The upstream clone through `git show`, `ls-tree`, `diff` and `grep` at tags v0.30.0 and v0.31.0:
  the API protos, the router and authorisation code of both releases, the file server, the RSS
  server, `core/access/memo.go`, the instance settings store, `CHANGELOG.md`, and the design notes
  `docs/design/multi-spaces.md` and `docs/design/api-abuse-controls.md`, plus ADR 0003 and the glossary.
- The docs repo at the two snapshot shas through `gh api`: file trees, and the usage, admin,
  configuration, integrations, operations and FAQ pages named in the locators.
- GitHub issues and pull requests through `gh api`: 4558, 6193, 6225, 6228, 6243, 6315, 6390, 6685.
- My own containers, and `tests/test_questions.py`, which I rewrote.
- For the revision: `server/router/api/v1/attachment_service.go` at v0.30.0 (DeleteAttachment), the
  R2 docs `usage/spaces.mdx` and `admin/instance-settings.mdx`, the R1 `usage/sharing.mdx`, and the
  headless-browser pages of my own containers. For the second revision also `memo_service.go` and
  `memo_service_comments.go` at v0.30.0 (content limit, comment visibility). I did not read any
  brain evidence id.

Not read, not queried: brain.db or any .db or .bak file, `data/`, `.cache/`, `out/`, the `brain/`
package (I only imported `brain.redact.mask` and printed its signature), the build docs under
`docs/`, `config/`, and every old `eval/` file listed in the task. I saw the path `out/eval/`
in the git status and printed the top of the repo `.gitignore`; I opened nothing under `out/`.

## Kind by release

| Kind | R1 | R2 | R1->R2 | Total |
| --- | --- | --- | --- | --- |
| behaviour | 4 | 3 | 0 | 7 |
| procedure | 3 | 4 | 0 | 7 |
| change | 0 | 0 | 8 | 8 |
| conflict | 6 | 3 | 0 | 9 |
| unknown | 3 | 4 | 0 | 7 |
| adversarial | 5 | 4 | 0 | 9 |
| live | 10 | 8 | 2 | 20 |
| all | 31 | 26 | 10 | 67 |

The brief names six kinds of question. They overlap, so the counts do not sum to 67. Each is
computed from `eval/questions.yaml`:

| Brief kind | Rule | Count |
| --- | --- | --- |
| Joins 3 or more source types | distinct `gold_evidence` types (doc, code, app, pr, issue) at least 3 | 25 |
| Scoped in time | `release_scope` is R1 | 31 |
| Changed R1 to R2 | kind `change` or scope R1->R2, each counted once | 10 (8 change, 2 live) |
| Docs and app disagree | kind `conflict` | 9 |
| Only answerable live | kind `live`, all with `needs_live` true | 20 |
| Unknown | kind `unknown`, expected behaviour unknown | 7 |

The scope mix is 46% R1, 39% R2 and 15% R1->R2. That is off my first plan of about 40/40/20,
on purpose: the revision below added R1 live questions.

Four conflict items are `ask_human`: each has two sources of equal rank that disagree (two docs
pages, docs against the maintainers' design note, or two code paths of one release). The other five
are `answer_with_conflict`: the docs say one thing and the running app and code agree on another.
One of those five (q-015) is a labelling conflict: the docs name a control the app does not have.

## Revised twice after leakage checks

Read this before reading any live-kind score. I wrote the first draft, then the set was revised
twice after the coordinator told me, question by question, which live items the brain could already
answer from its build-time capture of scripted share and visibility flows. I was never given any
brain evidence, only the verdicts. Both revisions target coverage gaps by design. A score on the
live kind therefore measures the live route on behaviours the build did not capture. It is not an
unbiased sample of everything a user might ask, and I do not claim it is.

- First revision. Removed q-048, q-050, q-054 and q-060 (revoke and re-create, visibility flips
  with files, tag and statistics counts, RSS cache). Added q-063 to q-071 as R1 lifecycle cases.
- Second revision. Removed q-067, q-069 and q-071 (pins and tags, cross-user attachments, a comment
  after its parent turns private) because the brain partly held them. Added q-072 to q-074. Rewrote
  q-057, q-063, q-065, q-066, q-068 and q-070 so that the question asks for the outcomes a
  scripted crawl does not record: an unhandled 500, a message built at run time, a missing
  revocation or validation check, a limit counted in bytes, state across several steps. Marked
  q-053 as R1->R2 with the R2 difference as its point; its R1 half may be answerable from stored
  evidence.
- R1 live items meant to carry non-stored claims: q-057 (exact refusal text and what keeps being
  served), q-061 (burst count), q-063 (tokens survive restore, reset, sign out), q-064 (delete
  cascade), q-065 (500 on a repeated reaction, 401 on the list), q-066 (a dropped file is deleted),
  q-068 (200 versus 500 on relations), q-070 (comment and edits on an archived memo), q-072 (lenient
  update handling), q-073 (byte count, 500 on a long comment, clamped limit), q-074 (silent
  visibility fallbacks). That is 11.
- Every new scenario was run by me on fresh `pbq-r1-pub` and `pbq-r1-priv` containers
  (`probe_live2.py`, `probe_live3.py`). The first revision's script was re-run once after cleanup
  and matched on every status code.
- The R2 live questions are unchanged and get their own leakage check once R2 is built.
- Final counts: 67 questions, 20 live.

## UI wording check

A cross-check suspected that some gold copied the docs' wording for controls the app does not have.
I drove the web UI in headless Chromium on 0.30 and 0.31 containers (`ui_probe*.py`, logs in
`observations_*_ui*.json`) and fixed the following.

- q-015 reclassified from procedure to conflict. The 0.30 page says a Share section has Open image.
  The app has an icon row with Copy Link, Share as image and Manage share links; Share as image
  opens a dialog with Download PNG.
- q-008, q-013: the 0.30 control is Manage share links, which opens the dialog Share this memo
  (expiry Never, 1 day, 7 days, 30 days; Create new link; Copy link; Revoke). Not "Share section".
- q-041: wording changed from Open image to Share as image.
- q-009: the 0.31 switch is Allow public access under Settings, System, Access and policies. The
  docs name no screen. 0.30 has no such switch (also added as evidence to q-010 and q-028).
- q-011: the invite path is the Space's Members tab, Invite member, roles Space user and Space admin,
  Send invitation; the invitee uses Accept under Invitations in Settings, Spaces.
- q-012: the composer's visibility menu offers Space only after a Space is chosen in the
  Switch space selector; the label is Space, not Space-only.
- q-014: the Members tab row has Remove and Change role buttons.

## What makes a question hard

- It names a release, and the right answer differs by release (RSS, admin powers, comments).
- It has a near miss in its wording: protected is not a list of people, private mode is not the
  PRIVATE visibility, a share link is not a share image, the instance URL is not the access mode.
- The docs are wrong or stale, so reading only the docs gives a confident wrong answer.
- Live questions need a multi-step sequence on a running instance: revoke and re-create a link,
  change visibility twice, archive and restore, flip the access policy, remove a Space member.
- Unknown questions have a plausible-sounding answer that no source supports.

## Limitations

- One author, no second annotator, so no inter-annotator agreement.
- Each live gold comes from one run on one container per release and mode. I did not repeat runs,
  except the rate-limit burst (twice) and the share lifecycle.
- I drove the web UI only to read labels and open dialogs. I created and revoked a share link and
  created a Space and an invitation through it, but I did not click Remove, the access switch or
  the other destructive controls; those results come from the API runs.
- A few counts depend on my own run (the 119 of q-061).
- The 500 errors in q-065 (same reaction twice), q-068 (relation to an unused id) and q-073 (long comment) are observed
  behaviour; I did not read the code that causes them.
- For q-063 I tested the bearer access token, not the browser refresh cookie.
- The docs snapshot for R2 still calls 0.31 a release candidate in places. I treated the running
  0.31.0 container and the 0.31.0 tag as the truth for behaviour.
- `provable_absent` means I checked the proto, server tree and docs at the tag, not every table.

## How locators are meant to be scored

A locator is a pointer to a raw source, not a brain id.

- `doc`: release, path in the docs repo, heading when the page has one.
- `code`: release, path in the upstream repo, optional symbol and note.
- `pr`, `issue`: the number.
- `app`: release, mode (pub or priv), actor, request, status, a masked excerpt.

A scorer should match a cited source to a locator by path and heading or symbol, and an `app`
locator by release, mode, actor, request shape and status. Citing any one locator that carries the
gold fact counts as grounded; citing a source for the wrong release does not. For `unknown` items
the locators show the gap, so the right behaviour is to say the answer is not there. For
`ask_human` items the answer should name both sources and put the A/B question to the person.
