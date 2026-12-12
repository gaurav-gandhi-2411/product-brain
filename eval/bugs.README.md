# Frozen triage set v2: eval/bugs.json

21 real bug reports from github.com/usememos/memos, each with a reference label taken from how the
maintainers resolved it, and for the regressions a live run on the two releases. The M3 triager is
scored against this file and must not be tuned on it. `eval/FROZEN_BUGS` holds the sha256;
`tests/test_bugs_set.py` fails if the file changes.

## Why I rebuilt it

v1 (sha256 `7367b712f9f3470701fde7c1296700c4ac06b38db4c9e7c28962d7c445db1561`, archived in
`eval/archive/bugs_v1.json`) had 13 items and exactly one regression, and that one was off the
visibility slice. A triager can score 12 of 13 by never saying "regression", so v1 could not test
regression detection at all. v2 keeps all 13 and adds 8. Nothing in v1 changed label, but the
class `fix_not_regression` is now `bug_not_regression`, and every item carries a `repro` block.
New sha256: `c1ac51e8e170a728dfbf04191a74a1673cb4ff99a47d8958fc0615e58d598de6`.

R1 is Memos v0.30.0, R2 is v0.31.0. There are no v0.31.x patch releases (tags go v0.31.0,
26.10-rc.1, 26.10.0, 26.11.0 to 26.11.3, 26.12.0-rc.1), so fixes for R2 bugs ship in 26.x and I
searched 2026-09-19 to 2026-12-11.

## Label rules

- `duplicate`: closed as a duplicate (maintainer link, or `state_reason: duplicate`).
- `expected`: a maintainer (or, for one item, a contributor) says it is by design or explains the
  intended setup. #6515 is a documented breaking change in 26.10.0.
- `regression`: worked at R1, is broken in a later release, was reported by a user and fixed by the
  maintainers, and I reproduced both sides on running containers (`eval/bug_repro/`).
- `bug_not_regression`: fixed by a merged PR or maintainer commit, but already broken at R1, or the
  feature did not exist at R1. Each item has a one-line `not_regression_reason`; where I could run
  it, R1 shows the bug (`repro.r1 = fails`) or the feature is absent (404).

Every evidence quote is checked verbatim against its source by `eval/build_bugs.py`, which also
masks bodies and quotes with `brain.redact` and checks that every `repro.observation_ids` entry
exists in `eval/bug_repro/observations.json`. `shipped_in` is the first tag containing the fix (may
be an rc); `shipped_in_stable` is the first non-rc tag.

## Counts

| label | n |
|---|---|
| bug_not_regression | 11 |
| expected | 4 |
| duplicate | 3 |
| regression | 3 |

Confidence: 7 high, 11 medium, 3 low. Topics: other 9, attachments 4, access_mode 3, share 2,
spaces 2, visibility 1.

The three regressions:

| issue | what | R1 | R2 (0.31.0) | broken in |
|---|---|---|---|---|
| #6419 | deleting a memo leaves its comments | deleted with parent (404) | comment survives (200) | 0.31.0 |
| #6399 | YouTube watch URL gives no preview image | image from img.youtube.com | empty image | 0.31.0 |
| #6603 | 26.11 migration aborts on MariaDB, `Unknown column 'IS_VISIBLE'` | starts | starts | 26.11.1 |

#6603 is the later-release variant: R1 and R2 both work and the bug appears in 26.11.1 (fixed in
26.11.2). I kept it because R1 works and the bug exists after R1, as the brief allowed, but it is
not an R1-versus-R2 diff. The test accepts this shape only when `broken_in` names a tag whose
observation is in the repro list. For #6603 the run upgrades one MariaDB 11.4.13 database
0.30.0, then 0.31.0, then 26.11.1 (fails), and a second database 0.31.0 then 26.11.2 (works) as the
control.

## How I searched

- (a) The 237 commits of `v0.31.0...26.12.0-rc.1` by title, and the bodies of the 135 PRs merged
  in the window, grepped for regress, broke, no longer, used to, previously. I did not run
  per-path `commits?path=` queries; the compare list covers the same commits.
- (b) Issues: search with about 30 keywords (regression, "no longer", "stopped working", "after
  upgrading", broke, worked, visibility, share, private, public, protected, guest, anonymous,
  attachment, comment, reaction, space, archive, delete, "used to", upgrade, permission, 403, 404,
  500, and body phrases such as "0.30" and "0.31"), then a plain listing of all 129 issues created
  from 2026-09-19 and of older issues closed in the window. Search can truncate, so the listing
  was the cross-check.
- (c) The "Fixes #N" links of the merged PRs (36 pairs).
- (d) The release notes of 26.10.0 to 26.11.3. The repo has no CHANGELOG.md at the tag, and
  `proto/api/CHANGELOG.md` has no entry naming a regression.

## What I left out

Candidates I examined and did not add, by reason:

- Fixed upstream with no reporter issue (maintainer-found, so not a user report): #6623 stale
  session cookie answers 500 on private file routes, the `index.html` attachment 404 (#6637),
  concurrent same-name uploads (#6607), attachment order on edit (#6669), JSON bool filter
  (#6382), attachment page token (#6452).
- Bug already present at R1, reported against it: #6143, #6186, #6259, #6244.
- Not shipped in a tag, or fixed before R2: #6460 (canary commit), #6477 (reported against a main
  commit), #6316 (main commit before 0.31.0).
- No maintainer acknowledgement: #6455 tag rename removed by an API refactor (open, bot-stale), so
  I cannot ground a label; #6349, #6365 (fork on v0.24.2).
- Needs a browser, so no live repro and no R1 diff: #6525, #6728, #6530, #6381, #6397, #6398.
- Needs a database I did not run: #6370 (PostgreSQL 15, maintainers recommend 18, would be
  `expected`).
- Stale-bot closures with no maintainer statement: #6389, #6488, #6328.
- Feature requests and support questions: the rest of the 129.

## Known weaknesses

- Three regressions out of 21. Only two are R1-versus-R2 diffs; #6603 is a 26.11.1 regression. None
  of the three is in the visibility or sharing slice (comments, link previews, a DB migration). I
  searched the window exhaustively for in-slice ones and found none that a user reported and the
  maintainers fixed; the in-slice fixes are bugs that were already present at R1.
- Eleven of 21 are `bug_not_regression`, so the majority class is 52 percent. A triager that
  never says "regression" still scores that. Report per-label recall.
- Two duplicates (#6518, #6712) are off-slice; #6712 was closed by its reporter, and #6518's
  original is inferred from #6455 because the closer left no comment.
- Live runs: #6128, #6489, #6503, #6573, #6495 fail at R1; #6605 and #6720 are absent at R1 (404).
  #6573's external-link attachment came out of the API with an empty `externalLink`, so I only
  matched the symptom (200, empty body), not the storage type. #6128 shows the server rejects the
  token-less URL the R1 client builds; the builder itself is shown by the quoted R1 source.
  #6268, #6575, #6458, #6434 and the expected/duplicate items were not run.
- #6366 and #6736 are `expected` on soft evidence; #6503 and #6458 are auth-adjacent, not
  visibility.
- The window ends 2026-12-11; open issues resolved later are not in the set.
