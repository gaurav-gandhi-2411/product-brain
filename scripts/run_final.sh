#!/bin/sh
# Step 3c and 5: memory protocol and final eval, 67 questions (36 at R2, 31 at R1), frozen agent.
# Usage: scripts/run_final.sh p1 | p2a | p2b | rescore
# Each run resumes from its own answers file, so a rerun after a stop continues where it left off.
# Runs that start live sandboxes must not overlap on the same question ids (container names are
# built from the question id), so R2 and R1 runs overlap but two R2 live runs never do.
PY=/d/ml-projects/product-brain/.venv/Scripts/python.exe
cd /d/ml-projects/product-brain || exit 1
E="$PY -m brain.cli eval --split all --repeats 1 --workers 3"
L=out/eval/brain_learned.db      # working copy of brain.db, written only in pass 1
S=out/eval/brain_learned_p1.db   # snapshot after pass 1, what pass 2 reads
case "$1" in
p1)
  [ -f "$L" ] || cp brain.db "$L"
  $E --release R2 --config full --learn --db "$L" --run-name fin_p1_r2 >> out/fin_p1_r2.log 2>&1 &
  $E --release R1 --config full --learn --db "$L" --run-name fin_p1_r1 >> out/fin_p1_r1.log 2>&1 &
  wait
  [ -f "$S" ] || cp "$L" "$S"
  ;;
p2a)  # R2 live runs, one after the other, each on its own copy of the snapshot
  for c in full:full no-memory:nomem no-graph:nograph; do
    n=${c#*:}; c=${c%:*}
    [ -f out/eval/db_$n.db ] || cp "$S" out/eval/db_$n.db
    $E --release R2 --config "$c" --db out/eval/db_$n.db --run-name fin_${n}_r2 >> out/fin_${n}_r2.log 2>&1
  done
  ;;
p2b)  # R1 full, R2 no-live (no sandboxes), R1 no-memory if time allows
  [ -f out/eval/db_full_r1.db ] || cp "$S" out/eval/db_full_r1.db
  $E --release R1 --config full --db out/eval/db_full_r1.db --run-name fin_full_r1 >> out/fin_full_r1.log 2>&1
  [ -f out/eval/db_nolive.db ] || cp "$S" out/eval/db_nolive.db
  $E --release R2 --config no-live --db out/eval/db_nolive.db --run-name fin_nolive_r2 >> out/fin_nolive_r2.log 2>&1
  [ -f out/eval/db_nomem_r1.db ] || cp "$S" out/eval/db_nomem_r1.db
  $E --release R1 --config no-memory --db out/eval/db_nomem_r1.db --run-name fin_nomem_r1 >> out/fin_nomem_r1.log 2>&1
  ;;
rescore)
  $PY -m brain.cli rescore --stem final/results_final --baseline full@R2 \
    --run full@R2=fin_full_r2:R2 --run no-memory@R2=fin_nomem_r2:R2 \
    --run no-graph@R2=fin_nograph_r2:R2 --run no-live@R2=fin_nolive_r2:R2 \
    --run full@R1=fin_full_r1:R1 --run learn-pass@R2=fin_p1_r2:R2 \
    --run learn-pass@R1=fin_p1_r1:R1 >> out/final_rescore.log 2>&1
  ;;
esac
