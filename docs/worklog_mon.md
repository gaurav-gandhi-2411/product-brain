## Step 4a: held-out bug collection

Built `eval/bugs_holdout.json` (8 items) from usememos/memos, frozen before any triager run.

Queries (all `gh api`, repo usememos/memos):

- `search/issues?q=repo:usememos/memos is:issue is:closed created:>2026-07-26` (183 issues, 2 pages)
- closed-issue comment searches: `duplicate`, `dup of`, `same as #`, `already reported`,
  `tracked in`, `see #`
- merged-PR searches since R1 in title/body: `regress`, `no longer`, `since 26`, `since v0.31`,
  `since 0.31`, `since 0.30`, `worked before`, `used to`, `broke`, `stopped`
- per-issue read: body, comments, timeline cross-references; fix PR bodies; local clone
  `git merge-base --is-ancestor` and `git tag --contains` for introducing commits

Counts: regression 2, expected 3, bug_not_regression 3, duplicate 0. In slice 4 of 8. 21 issues of
`bugs.json` excluded by number; `eval/archive/bugs_v1.json` has no overlap either (test enforces).
No duplicate outside `bugs.json` exists in the window, and the two regressions are weaker than the
ones in `bugs.json` (one main-branch only, one against v0.29.1); see
`eval/bugs_holdout.README.md`.

sha256 (LF-normalised) of `eval/bugs_holdout.json`:
`c91d372e53e511b2524b232a0a3a551a0185bedda3300624426c2d8b0c263fc5`, in
`eval/FROZEN_BUGS_HOLDOUT`. `.gitattributes`: `eval/*` replaced by `eval/**`.

The triager and brain commands were not run on these bugs and their brain knowledge was not read.

Time: about 8 minutes of wall clock by `date` between the first command and this entry (measured
with `date +%s` at start and now, the session clock).
