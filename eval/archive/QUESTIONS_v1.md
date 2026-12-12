# Evaluation questions (M2a)

62 questions about memo visibility and sharing in Memos 0.30.0 (R1) and 0.31.0 (R2). I wrote them and their gold answers before any retrieval or agent code existed, then froze the file (`eval/FROZEN`, sha256 over LF-normalised bytes, checked by `tests/test_questions.py`). If the set needs to change after this, it gets a new file and a new hash, not an edit.

## How I wrote it

Every gold answer comes from something I read or captured, never from what I remember about Memos:

- R1: the stored live observations (`data/raw/obs_R1.json`, 244 rows), the R1 doc pages, the v0.30.0 code and the R1 screenshots' DOM text. All 56 distinct R1 evidence ids are checked against `brain.db` by the test.
- R2: the brain has no R2 data until M4, so I made a small separate capture first. 286 HTTP observations (143 per container, public-started and private-started) in `data/raw/r2_peek.json`, produced by `scripts/r2_peek.py`, plus the R2 docs at `dotcom@47d9f262` and the v0.31.0 code and design doc. Nothing went into `brain.db`. `eval/r2_required_observations.yaml` lists the 52 `live:R2:` labels the gold relies on, with actor, request and expected status, so M4's capture has to reproduce them under the same ids.
- Each question carries an `author_note` saying exactly what I read to get the answer, and `gold_evidence` lists the ids a good answer may cite (scoring matches code ids by prefix, ignoring `@sha`).

`eval/calibration.yaml` holds five items whose verdict is not in doubt, for checking the judge before it scores anything.

## Counts

| kind | R1 | R2 | R1->R2 | total |
|---|---|---|---|---|
| behaviour | 4 | 5 | 0 | 9 |
| procedure | 3 | 4 | 1 | 8 |
| change | 0 | 0 | 9 | 9 |
| conflict | 6 | 5 | 0 | 11 |
| unknown | 5 | 3 | 0 | 8 |
| adversarial | 4 | 4 | 1 | 9 |
| live | 3 | 4 | 1 | 8 |
| all | 25 | 25 | 12 | 62 |

Expected behaviour: 40 answer, 11 answer_with_conflict, 8 unknown, 3 ask_human. 12 questions need a running instance (`needs_live`), either because the answer was only ever observed live or because the capture does not hold it.

## What makes a question hard

- Release traps: the same question has a different answer in R1 and R2 (admin reading a PRIVATE memo, what decides public mode), or the same answer in both and a model that invents a difference loses (q-023).
- Docs that are wrong: ten questions have a documented claim the running app contradicts, in R1 (C1, C2, C3, C5, C6) and in R2 (the "disable PUBLIC visibility" setting, admins' powers, who may mint share links).
- Real conflicts between sources of the same rank, where the right move is to ask. I found three and wrote them all up: q-033 (user docs against the maintainers' design doc on what an instance admin may do), q-037 (the same split on removing reactions, no live evidence) and q-034 (two places in the v0.30.0 code that disagree on admin access to a private memo's files, never probed live in R1). q-033 and q-037 are one underlying disagreement seen twice.
- Absence: eight unknowns have no answer in the evidence (three are provably absent by a 404 probe and flagged `provable_absent`), and several adversarial questions presuppose a feature that is not there.
- Presupposition and near-miss wording: PROTECTED against private mode, share link against share image, instance URL against access mode.

## Limitations

- One author. No second annotator, so no agreement figure; some gold answers are a judgment call (q-031 "same thing", q-012's registration caveat).
- The R2 peek is API-only apart from one browser request list. Questions about R2 screens (button labels, the Space switcher) are unknowns, not answers. The R2 docs also lag the code: the upgrade page still says 0.31.0-rc.1.
- I did not run an in-place upgrade; R1 to R2 answers compare two fresh instances.
- A few R2 gold claims rest on code or docs without a probe of that exact case: a Space admin editing another's memo (q-052, probed as a plain member), a pending invitee reading a SPACE memo (q-059), removing someone's reaction (q-037). The `author_note` on each says so.
- The ask_human items are correct for the captured evidence only. A system that can probe a running R1 instance could resolve q-034 itself; I scored the evidence-only path.
- Questions are plain-language in my own voice, so wording diversity is low, and the set is small enough that a few misses move the score by several points. No confidence intervals are implied.

## What I deliberately did not cover

Anything outside the slice: SSO and linked identities, storage backends, webhooks, the MCP endpoint, tags, Views, and editor behaviour. Releases after 0.31.0. Mobile layouts. Attachments served from S3. Performance and rate limits (0.31 adds write throttling that I saw in the code but did not measure). Space invitations by email, which do not exist.
