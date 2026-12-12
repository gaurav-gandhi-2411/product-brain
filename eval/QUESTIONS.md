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
  headless-browser pages of my own containers. I did not read any brain evidence id.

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

The scope mix is 46% R1, 39% R2 and 15% R1->R2. That is off my first plan of about 40/40/20,
on purpose: the revision below added R1 live questions.

Four conflict items are `ask_human`: each has two sources of equal rank that disagree (two docs
pages, docs against the maintainers' design note, or two code paths of one release). The other five
are `answer_with_conflict`: the docs say one thing and the running app and code agree on another.
One of those five (q-015) is a labelling conflict: the docs name a control the app does not have.

## What changed after the leakage check

I revised the set once after the coordinator told me which of my live questions the brain could
already answer from its build-time capture of scripted share and visibility flows. I was not given
any brain evidence, only the verdicts. This revision targets coverage gaps by design, so a score on
the live questions measures something the brain was not already shown. Be careful reading it as
an unbiased sample: I chose the new scenarios because the first set under-covered them.

- Removed q-048, q-050, q-054 and q-060 (revoke and re-create, visibility flips with files, tag and
  statistics counts, RSS cache). Their ids are not reused.
- Added q-063 to q-071, all R1 live: sessions after archive, restore, password reset and sign out;
  deleting a user; reactions per role; editing and deleting a shared memo; pins and tags; relations;
  attachments across users; archived memos per role; a comment after its parent turns private.
  Each was run by me on fresh `pbq-r1-pub` and `pbq-r1-priv` containers (`probe_live2.py`), and the
  re-run after cleanup matched the first run on every status code.
- Kept q-057 and q-061. Kept q-053 as an R1->R2 comparison; its R1 half may already be answerable
  from stored evidence, so its value is the R2 half and the difference.
- Left the R2 live questions as they were; they get checked once R2 is built.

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
- A few counts depend on my own run (the 119 of q-061, the tag counts of q-067).
- The 500 errors in q-065 (same reaction twice) and q-068 (relation to an unused id) are observed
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
