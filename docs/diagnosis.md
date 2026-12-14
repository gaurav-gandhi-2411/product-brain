# Dev diagnosis of the m6 runs

Scope: dev split only (eval/split.yaml, 39 questions: 20 in the R2 runs, 19 in the R1 run). No
test-split answer, trace or score was read; scripts/diagnose_dev.py filters every loader by
dev qid before it keeps a row. Every number below is in out/diagnosis_dev.json, written by
`.venv/Scripts/python.exe scripts/diagnose_dev.py`. Sources: out/eval/m6_r2_full, m6_r2_nograph,
m6_r2_nolive, m6_r2_nomemory, m6_r1_full (answers.jsonl), out/traces/<same names>,
out/results_claims.json (claim-level consensus), eval/questions.yaml, eval/gold_claims.yaml.

Read this with the base rate in mind: on dev, 36 of 39 answers fail the 0.7 claim-fraction bar
(full@R2 18 of 20, full@R1 18 of 19). The judges are strict about detail and the gold claims are
fine-grained, so "failure" here means "missed at least a third of the gold claims", not "wrong".
Mean claim fraction on dev is 0.36 (full@R2) and 0.38 (full@R1).

## 1. Route usage (dev)

A call is one `retrieve` step in the trace. Per-question means in brackets.

| config | n | graph | text | image | code_rg | live calls | live that ran | live refused |
|---|---|---|---|---|---|---|---|---|
| full@R2 | 20 | 28 (1.40) | 90 (4.50) | 2 (0.10) | 60 (3.00) | 28 (1.40) | 11 | 17 |
| no-graph@R2 | 20 | 0 | 97 (4.85) | 3 (0.15) | 55 (2.75) | 46 (2.30) | 17 | 29 |
| no-live@R2 | 20 | 30 (1.50) | 104 (5.20) | 2 (0.10) | 64 (3.20) | 0 | 0 | 0 |
| no-memory@R2 | 20 | 28 (1.40) | 90 (4.50) | 2 (0.10) | 60 (3.00) | 26 (1.30) | 11 | 15 |
| full@R1 | 19 | 21 (1.11) | 71 (3.74) | 4 (0.21) | 49 (2.58) | 20 (1.05) | 8 | 12 |

"Refused" are live calls that returned the error `live budget used: one investigation per
question` with 0 hits. The agent gets one real live investigation per question; the planner can
still pick live again in rounds 2 and 3 and those calls are wasted. In full@R2, 17 of 28 live
calls were refused. image is almost unused (0 to 4 calls per config).

Live against needs_live (questions.yaml), questions with at least one live call:

| config | needs_live: with live | needs_live: without live | not needs_live: with live |
|---|---|---|---|
| full@R2 | 7 of 8 | 1 | 4 of 12 |
| no-graph@R2 | 7 of 8 | 1 | 10 of 12 |
| no-memory@R2 | 7 of 8 | 1 | 4 of 12 |
| full@R1 | 4 of 4 | 0 | 4 of 15 |

no-live is excluded (live is disabled: 0 of 8 needs_live questions could use it). The
pre-classifier `live_hint` was set on 7 questions in the R2 runs and 5 in the R1 run, and every
one of them had a live call (7 of 7, 5 of 5). Without the hint, live was used on 4 of 13 (R2) and
3 of 14 (R1). In full@R2 the first live call came in round 1 for 9 questions and round 3 for 2.
The planner reply was unparseable once in full@R2, once in no-live and once in no-memory (the
agent falls back to default graph and text routes); never in no-graph or full@R1.

## 2. Error taxonomy

Failure: consensus claim fraction under 0.7 in out/results_claims.json (both judges, 1 / 0 /
0.5 per claim), for full@R2 (18 failures of 20 dev answers) and full@R1 (18 of 19). 36 failures
in all. Judges split on at least half of the claims in 15 of the 36.

Classification was done by hand: I read the question, the gold claims, the per-claim verdicts,
the rendered answer and its missing/conflict fields, and the trace routes for each of the 36.
One reader, no second opinion, so treat the boundaries as soft. The label and a one-line reason
for each failure are in LABELS in scripts/diagnose_dev.py (and under `failures` in the json).
Rules, applied in this order, first match wins:

1. judge_error: reading the answer myself, with half credit for a claim that is only partly
   stated, it states at least 0.7 of the gold claims. The consensus is then too low.
2. over_unknown: answer status is `unknown` and the gold behaviour is an answer. The cause is
   noted per case (usually the live result did not contain the needed observation).
3. missed_conflict: the gold behaviour is ask_human or answer_with_conflict and the answer did
   not surface the gold disagreement (resolved it without asking, or sided with one source).
4. wrong_release: a claim is true for one release but stated for the other, or the cited ids are
   from the wrong release. Mechanical backup: det check `locators_valid` (cited ids exist and
   belong to the scope).
5. retrieval_miss: the evidence needed for the missing claims is not in the context. I judged
   this from the answer's own `missing` list, the gold evidence rows (docs and code matched by
   path against the retrieved ids; app observations and UI steps checked by hand) and the trace.
6. other, with sub-tags: incomplete (right as far as it goes, omits gold claims, no abstention),
   claim_format (kind unknown: gives a verdict instead of naming what is missing, or hedges
   where the gold states absence), wrong_claim.

| class | full@R2 | full@R1 | total |
|---|---|---|---|
| retrieval_miss | 10 | 1 | 11 |
| over_unknown | 2 | 3 | 5 |
| missed_conflict | 1 | 2 | 3 |
| judge_error | 1 | 2 | 3 |
| wrong_release | 0 | 0 | 0 |
| other | 4 | 10 | 14 |
| total | 18 | 18 | 36 |

other splits into incomplete 10, claim_format 3, wrong_claim 1. wrong_release is 0 by my
reading, and the mechanical check agrees: `locators_valid` is false for 0 of the 36 failures
(`release_stated` is false for 4, which is a naming issue, not a wrong-release claim).
11 of the 36 failures are needs_live questions: 5 of the 11 retrieval_miss, 4 of the 5
over_unknown, 1 judge_error, 1 other. 19 of the 36 failed answers made a live call.

Examples (answer text against the gold claim; answers are quoted from the run, claims from
eval/gold_claims.yaml):

- retrieval_miss, full@R2 q-011 (procedure): answer "a Space admin invites an existing active
  user and picks a role"; claim "opens Settings, Spaces, opens the Space, goes to its Members
  tab and clicks Invite member". The answer's own missing field says no live observation shows
  the invite step. full@R2 q-053 (live): the missing list names the admin edit, visibility,
  delete, comment and reaction-removal results; the one live call that ran returned 14 hits,
  and three more were refused.
- over_unknown, full@R2 q-061: answer "I don't know ... no refusal for hitting a creation limit
  was observed"; gold "on 0.31 about 119 succeed and the remaining 11 are refused with HTTP
  429". One live investigation ran (7 hits) and two more live calls were refused. full@R1
  q-041: answer "I don't know ... the evidence doesn't say whether a picture you already made
  with 'Share as image' stops working"; gold "No ... revoking the link does not touch it".
  usage/sharing.mdx was in the retrieved ids.
- missed_conflict, full@R2 q-027 (gold: ask which source to trust): the conflict note says "the
  live observation outranks the docs, so I went with the live result" and the answer line says
  only "the docs and the live result disagree"; it never asks. full@R1 q-029: answer "No ...
  share links can only be made for top-level memos"; gold says the server allows it (200) and
  the doc is the odd one out. The conflict it did raise was an unrelated 0.21 issue.
- judge_error, full@R1 q-040: answer "'private mode' only stops anonymous visitors from seeing
  public memos. It does not make every memo private. Each memo keeps its own visibility"; claim
  "Private mode ... only decides whether logged-out visitors can read public content"; haiku no,
  qwen yes. full@R1 q-070: answer "Alice could also still edit the text and change the
  visibility (she switched it to Private)"; claim "alice can still edit its text (200) and
  switch it to PRIVATE"; haiku no, qwen yes. My reading is about 0.9 and 0.75, consensus 0.625.
- other (incomplete), full@R1 q-001: answer covers "you and the admin" and never says what
  someone who never logs in can do, though the question asks for it (claims 1 and 2 missing).
  full@R2 q-017: upgrade.mdx ("initialized once from the previous URL-based behavior") was in
  the cited context; the answer leaves it out.
- wrong_release: none to show.

Caveats on the labels. Both judges are noisy (haiku far stricter than qwen), so some "retrieval
miss" answers are also partly judge-strict (full@R2 q-052: the claim "bob gets 403 on private
and succeeds on protected and public" is plainly stated and both judges said no). The 3
judge_error cases are the ones where I would overrule the consensus claim fraction to pass;
changing the bar to my reading would move at most those 3 of 36. A different reader would
probably move a few retrieval_miss and incomplete cases against each other.

## 3. Graph cost and benefit (dev, R2 runs, full vs no-graph)

Only the R2 runs exist for no-graph, so n=20 (no adversarial questions fall in the R2 dev set).
Cells: mean claim fraction / binary accuracy (n).

| kind | full@R2 | no-graph@R2 |
|---|---|---|
| behaviour | 0.50 / 0.00 (1) | 0.38 / 0.00 (1) |
| change | 0.22 / 0.00 (5) | 0.20 / 0.00 (5) |
| conflict | 0.56 / 0.00 (2) | 0.68 / 0.50 (2) |
| live | 0.26 / 0.12 (8) | 0.21 / 0.00 (8) |
| procedure | 0.50 / 0.00 (2) | 0.35 / 0.00 (2) |
| unknown | 0.75 / 0.50 (2) | 0.73 / 0.50 (2) |
| all | 0.36 / 0.10 (20) | 0.33 / 0.10 (20) |

Paired over the same 20 questions: mean claim fraction full minus no-graph is +0.034; binary
correct, 1 question only full got and 1 only no-graph got. Cells with n of 1 or 2 carry no
information. This is a null result at this n, not evidence that the graph helps.

Cost per answer (dev, R2 runs):

| config | n | model calls | retrievals | packed evidence tokens | tokens in | tokens out | share of calls served from cache |
|---|---|---|---|---|---|---|---|
| full@R2 | 20 | 3.85 | 10.40 | 5617 | 250451 | 2168 | 0.60 |
| no-graph@R2 | 20 | 3.90 | 10.05 | 5409 | 27475 | 1999 | 0.03 |
| no-live@R2 | 20 | 3.85 | 10.00 | 5656 | 26869 | 2069 | 0.00 |
| no-memory@R2 | 20 | 3.85 | 10.30 | 5614 | 250407 | 2177 | 0.78 |
| full@R1 | 19 | 3.68 | 8.68 | 5297 | 256907 | 1754 | 0.64 |

Do not compare the `tokens in` column across configs. It follows the cache share, not the
config: a cached planner call in the q-006 trace records 99,081 tokens in, while the fresh runs
average about 7,000 per call (27,475 over 3.9 calls). My reading is that cached replays record
the cli's cache-read tokens, which I did not verify. The comparable cost measures are calls,
retrievals and packed evidence tokens, and they are the same within noise: removing the graph
changes calls by +0.05, retrievals by -0.35 and packed tokens by -207 per answer. What did move
is where the effort goes: without the graph the planner made 46 live calls against 28 (17
against 11 that actually ran) and 97 text calls against 90. So on dev the graph costs about
1.4 retrievals per question, buys +0.034 claim fraction that cannot be told from zero, and
holds the planner back from asking live more often. Wall time is not reported (cached replays
make it meaningless).

## 4. What the top error classes suggest

By raw count the top two are `other` (14) and `retrieval_miss` (11). `other` is a residual and
10 of its 14 are one pattern, incomplete answers, so I take that pattern as the second class.

1. retrieval_miss (11; 10 of them in full@R2; 5 on needs_live questions). Most cases need a
   scripted live result or a UI step that is not in stored evidence. The live route is given
   one investigation per question, the planner is not told, and 29 of the 48 live calls in the
   full runs (17 of 28 and 12 of 20) were refused. Fix candidate: after the first investigation
   remove `live` from the allowed routes (so rounds 2 and 3 are not spent on it), and allow a
   second investigation whose goal is built from the planner's `missing` list. For procedure
   questions (q-008, q-011, q-012) also force one `image` call in round 1, since the UI path
   lives in screenshot captions and the image route was used 0 to 1 times on them.
2. other / incomplete (10 of 14). The answer is right as far as it goes and drops claims, even
   when the evidence was in context (q-001 never answers the part about visitors; q-017 and q-031
   leave out retrieved detail). Fix candidate: have the answer JSON list the sub-questions of
   the question first and require a claim per sub-question, and raise MAX_CLAIMS from 5 for
   multi-part questions. This is a prompt and validation change, not a retrieval one.

Next in line, not top two: over_unknown (5, 4 of them needs_live), where the live result was
present but cut off or did not contain the burst or sequence, which points at the same live
investigation limits as class 1.

Hypothesis "a try-it question routes live". Supported by the route data as far as choice of
route goes: 11 of 12 needs_live dev questions in the full runs had a live call (7 of 8 and 4
of 4), against 8 of 27 other questions, and all 12 questions where the pre-classifier set
live_hint had one. It is not what limits accuracy: 11 of those 12 needs_live questions still
fail, and all of them got only one live investigation. The one needs_live question without a
live call did not fail (all 11 failing needs_live questions made a live call). Caveats: n is 12,
there is one run per config with no repeats, and the claim-level judges disagree on 15 of the 36
failures, so small shifts in the fail count are within judge noise.

## Addendum: entity-anchored retrieval (step B2)

Adding a deterministic entity step before planning (matched entities, their facts one hop, alias-expanded text search; on average 35 extra evidence items per answer) did not move dev claim fraction under scoring v3: 0.195 to 0.200, diff +0.005 [-0.054, +0.065], up 7 down 8, n=39. The pre-set gate (delta > +0.067 and CI lower bound > 0) failed, so the change was reverted. This does not show retrieval misses are not the bottleneck; it shows this one design, with this packer budget, did not help on 39 questions with one run each. Details in docs/worklog_mon.md, step B2/B3.
