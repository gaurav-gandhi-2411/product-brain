# Why v1 triage missed the expected and regression bugs

I rebuilt the context v1 packed for each of the 7 bugs (same packer, same retriever, no model call)
and looked for doc or intent evidence and for R1 facts about the reported behaviour. Token counts
are the packer's estimate against the 1,500 budget. "issue/pr" is the share of the packed tokens
that came from issue and PR rows or facts whose only evidence is an issue or PR. The maintainer
discussion is never used.

Expected (v1 got 0 of 4):

- bug-01 #6131: 1463 tokens, 1291 issue/pr, 56 doc. Docs packed: sharing share-links, reactions.
  The R2 doc hits on viewer rules never fit. No intent evidence for the private-instance login
  behaviour in the context. v1 said duplicate of #6140.
- bug-05 #6366: 1473 tokens, 562 issue/pr, 257 doc. The spaces design doc is packed (space
  memo visible to active members). Intent evidence was present and v1 still said
  bug_not_regression, so the rubric never told it to weigh design intent. The label is soft.
- bug-10 #6736: 1500 tokens, 694 issue/pr, 117 doc. Docs packed are visibility levels. No doc,
  ui, test or code row mentions pinning anywhere in the brain, only the reported_issue fact for
  #3560. No intent evidence exists to pack. v1 said duplicate of #3560.
- bug-18 #6515: 1483 tokens, 669 issue/pr, 102 doc. No doc mentions
  PDFs; the only pdf rows are the static-file code at R1 and R2, which were not packed. No intent
  evidence in the brain.

Regression (v1 got 0 of 3):

- bug-13 #6419: 1500 tokens, 885 issue/pr, 240 code, 18 doc. R1 facts on DeleteMemo cover
  permissions only; nothing says comments go with the parent. An R1 crawl row for a deleted memo
  exists but yields no fact about comments. No R1 fact about the reported behaviour.
- bug-14 #6399: 1500 tokens, 779 issue/pr, 103 doc. No row in any doc, ui, test or code source at
  R1 or R2 mentions YouTube or link previews. No R1 fact.
- bug-15 #6603: 1466 tokens, 560 issue/pr, 109 doc. No row mentions MariaDB or the migration
  (the upgrade doc matched but was not packed). No R1 fact. The break is in 26.11.1, after R2.

Causes:

1. The packer fills facts first, then evidence, and v1 gives issue and PR candidates a 10+ score
   so duplicates survive. Across the 7 that is 38 to 88 percent of the budget. Doc sections come
   last and are cut. v2 reserves 40 percent for doc facts and doc sections.
2. The rubric asks for evidence of R1 behaviour and says nothing about design intent, so a
   documented behaviour reads as a plain bug. v2 names the doc as the first thing to read for
   `expected`.
3. Doc reserve cannot help bug-10 and bug-18: the brain holds no intent text for pinning or PDFs.
   Those two stay a coverage gap, and nothing live can fill them, since intent is not observable.
4. For the three regressions the brain has no R1 behaviour fact at all, so "it worked at R1" can
   only come from the reporter. That is the case for live reproduction on R1 and R2. Only #6419
   looks reproducible with the http and browser tools. #6399 needs the public internet and #6603 a
   MariaDB upgrade to a later release, so I expect the gate to refuse both.
