# Held-out triage set: eval/bugs_holdout.json

8 real bug reports from github.com/usememos/memos, collected after the triager design was fixed and
frozen before any run. They are not in `eval/bugs.json` or `eval/archive/`. Nobody ran the triager
or any brain command on them, and the brain's memory of them was not consulted. The commit
timestamp of this file is the frozen-before-run proof; `eval/FROZEN_BUGS_HOLDOUT` holds the sha256
and `tests/test_bugs_holdout.py` fails if the file changes.

Schema is the one of `eval/bugs.json`, plus `label_basis` (what the label rests on) and `in_slice`
(true when the topic is visibility, sharing, access mode, attachments, RSS or spaces). Built by
`eval/build_bugs_holdout.py`, which reuses `eval/build_bugs.py` for fetching, `brain.redact.mask`
masking and the verbatim-quote check (every quote is checked against its source, bodies and
quotes are masked). Label rules are the ones in `eval/bugs.README.md`.

## Counts

| label | n |
|---|---|
| regression | 2 |
| expected | 3 |
| bug_not_regression | 3 |
| duplicate | 0 |

In slice 4 of 8. Topics: other 4, attachments 3, spaces 1. Confidence: 4 high, 4 medium, 0 low.

| issue | label | in slice | basis | what |
|---|---|---|---|---|
| #6316 | regression | yes | fix_pr_text+git_history | attachment remove button invisible in the editor (main only) |
| #6119 | regression | no | reporter_report+fix_commit | emoji paste broken in the new editor (vs v0.29.1) |
| #6370 | expected | no | maintainer_text | "v0.31 broken on postgres 15", maintainer: use 18 |
| #6342 | expected | no | maintainer_text | SSO sign-in does not auto-link same-username account |
| #6407 | expected | yes | maintainer_text | deployment storage JSON `type`, docs example corrected |
| #6689 | bug_not_regression | yes | fix_pr_text | Space title missing in the visibility popover |
| #6283 | bug_not_regression | yes | fix_pr_text | large upload buffered in memory |
| #6139 | bug_not_regression | no | fix_pr_text | MCP memo with attachments returns `null` for `motionMedia` |

## Selection method

R1 is v0.30.0 (2026-07-26). I listed all 183 closed issues created after it (search API, two
pages of 100: `repo:usememos/memos is:issue is:closed created:>2026-07-26`), dropped the 21
already in `bugs.json`, read the titles, then read the body and every comment of about 35 of the
rest. Keyword probes used: closed issues with `duplicate`, `dup of`, `same as #`, `already
reported`, `tracked in`, `see #` in comments; merged PRs since R1 with `regress`, `no longer`,
`since 26`, `since v0.31`, `since 0.31`, `since 0.30`, `worked before`, `used to`, `broke`,
`stopped` in title or body. For the regressions I read the fix PR text and checked the
introducing commit against the tags with `git merge-base --is-ancestor` and `git tag --contains`
in the local clone.

## The regression problem (read this)

The tracker has very few regressions in or near the slice, and the earlier search for `bugs.json`
already took the clean ones (#6419, #6399, #6603). Fewer than 2 qualify in the slice, so I widened
to any area. Even so, neither of the two is a clean release regression:

- #6316 is the only one that is a worked-at-R1 case with a named cause: PR #6324 names the
  introducing commit `98d8322` (2026-09-11, not in v0.30.0) and the maintainer merged the fix on
  2026-09-14. But both commits sit inside `v0.31.0-rc.2`, so no tag was ever released broken and
  it was reported against `main`. It is a regression against R1 on the main branch only. R1's
  `AttachmentListEditor.tsx` has the remove button. Not run live.
- #6119 is broken at R1 itself (reported on v0.30, fixed in `b4fefa94d`, first in
  v0.31.0-rc.1). It is a regression against v0.29.1 (the report names v0.29.1 as the previous
  working version), not against R1. Marked with `regression_baseline: "v0.29.1"`. It is the weakest
  regression label in the set: the maintainer wrote only "Fixed in <commit>". Not run live.

Neither has a live repro, so both have `repro: not_run/not_run`. A triager that treats R1 as the
baseline should be expected to call #6119 something else; that is a fault of the label, not
the triager, and I would rather the number show it than hide it.

## What I left out

- Feature requests resolved by a feature (no label fits): #6123 (private mode toggle, fixed by
  #6225, in slice), #6700 (space admins edit others' memos, in slice), #6174, #6162.
- No duplicate with a maintainer link or `state_reason: duplicate` outside `bugs.json` exists in
  the window: the only `duplicate` closures are #6140, #6518, #6712, all already used. #6711
  is the original of #6712, a normal fix, not a duplicate. So the held-out set has no duplicate
  item and cannot test that label.
- Reported against `main` or a canary and fixed before release, no regression label possible:
  #6477 (footnote rendering, both commits in 26.10.0-rc.2), #6460 (unreleased storage format).
- Needs a browser or is a new feature's own bug, so not a regression: #6728, #6525, #6610, #6643,
  #6665, #6589, #6582, #6547, #6517, #6657, #6550 (editor and calendar bugs in code that did not
  exist at R1 or that I could not diff against R1).
- Custom URI links #6530: R1 rendered markdown with react-markdown 10, whose default URL transform
  I believe also drops custom schemes, so it is probably `bug_not_regression`, but I did not
  verify that and the evidence is not in the memos source, so I left it out.
- External service change: #6240 (Carto tiles started requiring a key).
- Security report on a very old version #6391, stale closures with no maintainer statement
  (#6173, #6162), whitespace-only memo #6742 (not about Spaces, despite the title).

## Honest limits

- The set is small (8). Per-label recall is noisy: with 2 regressions, one miss moves regression
  recall by 50 points. Report counts next to rates, and treat per-label numbers as indicative.
- No duplicate item, so this set says nothing about duplicate detection.
- Only 4 of 8 are in the slice; 3 of the 8 items are `expected`, a larger share than in
  `bugs.json`.
- No item was run live. Every `repro` is `not_run`, and `label_basis` records that the labels rest
  on maintainer text, PR text and git history. #6689's reason (Spaces absent at R1) is carried
  from the earlier live 404 on `/api/v1/spaces` (docs/decisions.md D1), not re-measured.
- `shipped_in` comes from tag ancestry via the GitHub compare API. For #6283 (fix PR #6286) and
  #6689 (#6690) it is null: the compare against every tag says `diverged`, so the field says
  nothing about whether it shipped; do not read null as unshipped.
- #6407 and #6342 are closed `not_planned` and #6370 too; their label is the maintainer's
  explanation, not a code fix. #6407's docs example was wrong, so it is arguably a docs bug that
  the maintainer fixed; I kept `expected` because the maintainer's answer is "use this value".
- Collected on 2026-12-14 from issues closed by then; issues still open or closed later are not in
  the set.
