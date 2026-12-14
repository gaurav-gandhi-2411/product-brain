#!/bin/sh
# Step A1: rescore existing answers with method v3 (calibrated judges plus literal pre-check).
# No agent runs. Usage: scripts/run_judges_v3.sh calibrate | m6 | final | dev
# Needs `calibrate` first (writes out/final/judges_v3/calibration.json). Local ollama models run
# one at a time on the GPU: llama is the only model that makes fresh local calls here.
PY=/d/ml-projects/product-brain/.venv/Scripts/python.exe
cd /d/ml-projects/product-brain || exit 1
R="$PY -m brain.cli rescore --method v3"
case "$1" in
calibrate)
  $PY -m brain.cli calibrate >> out/judges_v3_calibrate.log 2>&1
  ;;
m6)
  $R --stem final/judges_v3/results_m6 --baseline full@R2 >> out/judges_v3_m6.log 2>&1
  ;;
final)
  $R --stem final/judges_v3/results_final --baseline full@R2 \
    --run full@R2=fin_full_r2:R2 --run no-memory@R2=fin_nomem_r2:R2 \
    --run no-graph@R2=fin_nograph_r2:R2 --run no-live@R2=fin_nolive_r2:R2 \
    --run full@R1=fin_full_r1:R1 --run learn-pass@R2=fin_p1_r2:R2 \
    --run learn-pass@R1=fin_p1_r1:R1 >> out/judges_v3_final.log 2>&1
  ;;
dev)
  # baseline is the m6 full runs (all questions scored, the dev table keeps the dev ones)
  $R --stem final/judges_v3/results_dev --baseline base@R2 --combine none \
    --run base@R2=m6_r2_full:R2 --run base@R1=m6_r1_full:R1 \
    --run 3a@R2=dev_s3_3a_r2:R2 --run 3a@R1=dev_s3_3a_r1:R1 \
    --run f1@R2=dev_s3_f1_r2:R2 --run f1@R1=dev_s3_f1_r1:R1 \
    --run f2b@R2=dev_s3_f2b_r2:R2 --run f2b@R1=dev_s3_f2b_r1:R1 >> out/judges_v3_dev.log 2>&1
  ;;
ea_dev)
  # step B2: entity-anchored retrieval on dev, with the m6 baseline rescored from the cache
  $R --stem final/judges_v3/results_ea_dev --baseline base@R2 --combine none \
    --run base@R2=m6_r2_full:R2 --run base@R1=m6_r1_full:R1 \
    --run ea@R2=ea_dev_r2:R2 --run ea@R1=ea_dev_r1:R1 --llama-workers 0 \
    >> out/judges_v3_ea_dev.log 2>&1
  ;;
a4)
  # clean reference run fin2_full_r2, the three other fin2_* runs, all older runs, m6 runs
  $R --stem final/judges_v3/results_a4 --baseline full-clean@R2 --combine none \
    --run full-clean@R2=fin2_full_r2:R2 --run full-old@R2=fin_full_r2:R2 \
    --run full-prelearn@R2=fin2_full_prelearn_r2:R2 --run no-memory@R2=fin_nomem_r2:R2 \
    --run no-graph@R2=fin_nograph_r2:R2 --run no-live-mem@R2=fin_nolive_r2:R2 \
    --run no-live-clean@R2=fin2_nolive_clean_r2:R2 --run no-live-fresh@R2=fin2_nolive_fresh_r2:R2 \
    --run learn-pass@R2=fin_p1_r2:R2 --run learn-pass@R1=fin_p1_r1:R1 \
    --run full@R1=fin_full_r1:R1 --run m6-full@R2=m6_r2_full:R2 \
    --run m6-nograph@R2=m6_r2_nograph:R2 --run m6-nolive@R2=m6_r2_nolive:R2 \
    --run m6-nomemory@R2=m6_r2_nomemory:R2 --run m6-full@R1=m6_r1_full:R1 --llama-workers 0 \
    >> out/judges_v3_a4.log 2>&1
  ;;
esac
