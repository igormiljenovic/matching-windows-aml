#!/usr/bin/env bash
# Development study: ensemble-calibrated combination variants on the development datasets (R = 10).
set -euo pipefail
cd "$(dirname "$0")/.."
for D in HI-Small LI-Small TransXion; do
  bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --members 10 ${EXTRA:-} > "results/dev_ens_${D}${SUFFIX:-}.log" 2>&1
done
echo done
