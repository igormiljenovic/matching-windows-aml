#!/usr/bin/env bash
# Main HI-Small experiments: full model with baselines, region ablation, ensemble calibration.
set -euo pipefail
cd "$(dirname "$0")/.."
S="${1:-HI-Small}"
bash scripts/run.sh scripts/exp_nested.py --split "$S" > "results/main_${S}.log" 2>&1
bash scripts/run_region_ablation.sh "$S"
for r in metis flat hash; do
  bash scripts/run.sh scripts/exp_ensemble.py --split "$S" --regions "$r" --members 5 > "results/ensemble_${S}_${r}.log" 2>&1
done
echo all done
