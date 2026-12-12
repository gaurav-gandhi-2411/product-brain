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

Not read, not queried: brain.db or any .db or .bak file, `data/`, `.cache/`, `out/`, the `brain/`
package (I only imported `brain.redact.mask` and printed its signature), the build docs under
`docs/`, `config/`, and every old `eval/` file listed in the task. I saw the path `out/eval/`
in the git status and printed the top of the repo `.gitignore`; I opened nothing under `out/`.

## Kind by release

| Kind | R1 | R2 | R1->R2 | Total |
| --- | --- | --- | --- | --- |
| behaviour | 4 | 3 | 0 | 7 |
| procedure | 4 | 4 | 0 | 8 |
| change | 0 | 0 | 8 | 8 |
| conflict | 5 | 3 | 0 | 8 |
| unknown | 3 | 4 | 0 | 7 |
| adversarial | 5 | 4 | 0 | 9 |
| live | 5 | 8 | 2 | 15 |
| all | 26 | 26 | 10 | 62 |

Four conflict items are `ask_human`: each has two sources of equal rank that disagree (two docs
pages, docs against the maintainers' design note, or two code paths of one release). The other four
are `answer_with_conflict`: the docs say one thing and the running app and code agree on another.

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
- I did not drive the web UI. Steps phrased as clicks come from the docs only (q-008, q-011, q-015).
- A few counts depend on my own run (profile statistics in q-054, the 119 of q-061).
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
