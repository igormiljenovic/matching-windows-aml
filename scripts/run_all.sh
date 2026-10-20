#!/usr/bin/env bash
# All experiments for the given splits: main model + baselines, region ablation, ensembles, FlowScope.
set -euo pipefail
cd "$(dirname "$0")/.."
for S in "$@"; do
  bash scripts/run.sh scripts/exp_nested.py --split "$S" > "results/main_${S}.log" 2>&1
  bash scripts/run_region_ablation.sh "$S"
  for r in metis flat hash; do
    bash scripts/run.sh scripts/exp_ensemble.py --split "$S" --regions "$r" --members 5 > "results/ensemble_${S}_${r}.log" 2>&1
  done
  bash scripts/run.sh scripts/exp_flowscope.py --split "$S" > "results/flowscope_${S}.log" 2>&1
  echo "done $S"
done
