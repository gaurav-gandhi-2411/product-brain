#!/bin/sh
# M6 test-split runs, one repeat each, in priority order. Each run resumes from its own
# answers file, so rerunning this script after a usage-limit stop continues where it left off.
PY=/d/ml-projects/product-brain/.venv/Scripts/python.exe
cd /d/ml-projects/product-brain || exit 1
run() {
  "$PY" -m brain.cli eval --release "$1" --config "$2" --split test --repeats 1 --workers 3 \
    --run-name "$3" >> out/m6.log 2>&1
}
run R2 full m6_r2_full
run R2 no-graph m6_r2_nograph
run R2 no-live m6_r2_nolive
run R2 no-memory m6_r2_nomemory
run R1 full m6_r1_full
echo done >> out/m6.log
