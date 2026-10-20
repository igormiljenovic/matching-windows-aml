#!/usr/bin/env bash
# Development study: payment-format vs per-account amount null on the development datasets.
set -euo pipefail
cd "$(dirname "$0")/.."
for D in HI-Small LI-Small TransXion; do
  for A in fmt account; do
    bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --amount-null "$A" --no-baselines > "results/dev_amount_${D}_${A}.log" 2>&1
  done
done
echo done
