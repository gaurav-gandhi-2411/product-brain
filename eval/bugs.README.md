# Frozen triage set: eval/bugs.json

13 real bug reports from github.com/usememos/memos, each with a reference label taken from how the
maintainers resolved it. The M3 triager is scored against this file and must not be tuned on it.
`eval/FROZEN_BUGS` holds the sha256; `tests/test_bugs_set.py` fails if the file changes.

## How I selected them

1. Searched `repo:usememos/memos is:issue created:>=2026-07-26` (the R1 date) through 2026-12-11 with
   about 45 keywords (visibility, share, token, public, private, protected, guest, anonymous,
   access mode, instance url, attachment, rss, space, invitation, member, permission, 401, 403,
   explore, login, blur, regression, "no longer", duplicate, "by design", and so on). Union: 209
   issues.
2. Kept only bug or unexpected-behaviour reports with a resolution: closed as duplicate, closed by a
   merged PR, or a maintainer saying it works as intended. Read each kept thread myself.
3. Did not widen backwards: 13 in-window items qualified, 10 in the slice and 3 off-slice (see
   weaknesses). `pre_R1` is false everywhere.

## Label rules

- `duplicate`: closed as a duplicate, with the maintainer or contributor link as evidence.
- `expected`: a maintainer (or, for one item, a contributor) says it is by design or explains the
  intended setup, no code change.
- `regression`: a merged PR fixes it and the PR text says it regresses earlier behaviour, and I
  checked that the old behaviour existed at v0.30.0 (R1) in the upstream code.
- `fix_not_regression`: a merged PR (or maintainer commit) fixes it, but the bug was already in the
  v0.30.0 code, or the feature did not exist at R1. Every such item carries an `r1_code` quote or
  the D1 note that spaces are absent at R1.

Every evidence quote is checked verbatim against its source by `eval/build_bugs.py`; the script
also masks bodies and quotes with `brain.redact`. `shipped_in` is the first tag containing the fix
(may be an rc); `shipped_in_stable` is the first non-rc tag.

## Counts

| label | n |
|---|---|
| fix_not_regression | 8 |
| expected | 3 |
| duplicate | 1 |
| regression | 1 |

Confidence: 4 high, 6 medium, 3 low. Topics: access_mode 3, share 2, attachments 2, spaces 2,
visibility 1, other 3.

## What I left out

Of 209 candidates: 36 still open (no resolution); 58 closed not_planned (almost all stale-bot
closures or feature requests, none with a maintainer statement that fit); 115 closed completed or
duplicate. Of those 115, I read 14 individually and rejected them:

- feature request or support question: 6123, 6173, 6178, 6431
- no resolution evidence in the thread: 6349, 6365
- fixed before R1 (reported on v0.25.2): 6391
- docs-only fix: 6407
- wrong repo: 6444
- real bug but off-slice (blur, MCP, editor UI): 6139, 6154, 6158, 6316, 6495

The other 101 I rejected from the title alone (editor, tags, IME, theming, SSO); that screen is
weaker than the per-thread reads.

## Known weaknesses

- Small n. One duplicate and one regression cannot support a per-label score, only a sanity check.
- Almost no regressions. Every in-slice fix turned out to be a bug already present in v0.30.0, so
  the single `regression` item (#6419, memo deletion, `slice_topic: other`) is outside the
  visibility slice. I kept it because it is the only clean regression-vs-R1 report in the window.
- Labels come from maintainers' wording and PR text, not from re-running both releases. For the
  `fix_not_regression` items I checked R1 by reading v0.30.0 source, not by reproducing the bug.
- #6366 and #6736 are `expected` on soft evidence (a maintainer UX explanation that also shipped a
  UI change, and a contributor's "by design"), both marked as such.
- #6503 and #6458 are auth-adjacent, not visibility.
- The window ends 2026-12-11; open issues that get resolved later are not in the set.
