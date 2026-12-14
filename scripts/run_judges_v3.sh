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
esac
