# M5 demo: live findings kept as facts, a rerun that skips the live look, one correction

Everything ran on copies under `%TEMP%\claude\product-brain\20261214\`. brain.db was only read
(its last write, 01:58:15 IST, is the same instant as the last line of out/m6.log). Procedure
replay stays cut. Numbers are from out/triage2_report.json, out/m5_retriage.json and the ask
transcripts named below; one run each, so differences of a few seconds are noise.

## (a) A live finding persisted as fact

Command (the full v2 triage, which investigates and writes to `triage_v2.db`):

    .venv\Scripts\python.exe -m brain.cli triage --v2

Of the 21 bugs, 10 reached the gate (the brain was insufficient) and 8 were reproducible, so
8 pairs (16 investigations, R1 then R2, pub mode, at most 8 steps) ran. They wrote **106 facts**
with `created_by='live'`, from 69 distinct `live:` observation ids:

| validity | facts | meaning |
|---|---|---|
| valid R1..R1, status retired | 39 | seen at R1 only |
| valid R1..now | 24 | seen at both releases |
| valid R2..now | 43 | seen at R2 only |

By predicate: 39 `observed_response` (request and status), 67 `observed_finding` (what the run
reported). Per report: #6366 19, #6419 15, #6495 5, #6515 17, #6518 9, #6605 11, #6720 13,
#6736 17. Example, #6495: fact 868 `GET /.well-known/oauth-protected-resource/mcp as guest |
observed_response | status 200`, valid R1..now, evidence `live:R1:tri6495:1` and
`live:R2:tri6495:1`. Each fact carries every observation id that supports it, and the
observations are stored as `live_observation` sources, so check_staleness holds (unit test).

## (b) Same bug twice: the second run skips the live look

Command:

    .venv\Scripts\python.exe scripts\m5_retriage.py bug-19 bug-20 --db <temp>\triage_v2.db

| bug | run | model calls | investigations | tokens in/out | wall s | label |
|---|---|---|---|---|---|---|
| bug-19 #6495 | first | 8 | 2 | 15837 / 1351 | 26.0 | bug_not_regression |
| bug-19 #6495 | second | 1 | 0 | 4316 / 171 | 3.6 | bug_not_regression |
| bug-20 #6720 | first | 11 | 2 | 23041 / 3605 | 62.9 | bug_not_regression |
| bug-20 #6720 | second | 1 | 0 | 4543 / 410 | 0.2 | bug_not_regression |

Both labels are unchanged and both are correct. The sufficiency test found matches this time
(bug-19: 7 at R1 and 5 at R2, bug-20: 1 and 1, against 0 and 0 on the first run), so neither
went to the gate. Caveats: the second run reads the facts with memory on, which the first pass
keeps off on purpose; bug-20's label call was a cache hit (cached 1), so its 0.2 s is not a
real latency; bug-19's second run read 7 R1 matches that may include facts from other bugs'
runs, since the sufficiency test is not restricted to one report. Two bugs is a demonstration,
not a measurement of how often this works.

## (c) brain correct

`brain correct "<fact or answer>" "<correction>" [--obj O] [--release R2] [--db copy]` finds the
fact (`fact:<id>` or words), retires it as valid R1..R1, writes a Correction node, a source
`correction:<release>:<hash>` and a new fact with `created_by='correction'` valid from R2.
It starts at the second release only, because check_staleness requires a retired fact to end
at R1. The default db is brain.db; the demo always passed a copy.

A real wrong answer exists: q-006 (m6_r2_full, both judges `wrong`): "On 0.31 bob leaves a
comment on my public memo and doesn't touch any visibility option. Who will see his comment?"
Gold: the omitted visibility defaults to PRIVATE, only bob sees it. The agent answered that the
comment is public, trusting a crawl observation where the comment was created public.

    copy of brain.db -> m5_q006.db
    .venv\Scripts\python.exe -m brain.cli ask "<q-006>" --release R2 --db m5_q006.db
    .venv\Scripts\python.exe -m brain.cli correct fact:140 "In 0.31 a comment created without a visibility is PRIVATE: only its author sees it, it does not take the parent memo's visibility." --obj "guest: no" --release R2 --db m5_q006.db
    .venv\Scripts\python.exe -m brain.cli ask "<q-006>" --release R2 --db m5_q006.db

| | answer | rounds, calls, wall |
|---|---|---|
| before | the comment is public, anyone can read it; "I followed the live observation" | 3, 4, 0.5 s (cache hit) |
| after | saved as private, only bob (plus an instance admin) can see it | 3, 4, 41.4 s |

The answer changed in the direction of the gold answer, and the added "plus an instance admin"
is the model's own reading of a live observation, so it is better but not fully right. Fact 140
(`comment on public memo | visible_to | guest: yes`, R1..now) became valid R1..R1; fact 780 is
the correction. The correction text is mine, taken from the gold answer and the R2 docs; I did
not check it against a maintainer.

Negative case, kept because it matters: on the question "Can a signed-in user who does not own a
public memo create a share link for it?" (`--no-live`, same flow, `fact:304` corrected to
`non-owner signed-in user: yes`) the answer stayed "No". The agent saw the correction and
rejected it: ui, code and doc evidence all agree with the old fact, and live-rank evidence
outranks an issue-level one. That is the right behaviour for a false correction, and it means a
correction beats weak evidence, not strong evidence.
