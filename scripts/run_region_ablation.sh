#!/usr/bin/env bash
# Region-model ablation: nested null with METIS / Leiden regions vs. flat null vs. structure-free hash regions.
set -euo pipefail
cd "$(dirname "$0")/.."
SPLIT="${1:-HI-Small}"
for r in flat hash leiden; do
  bash scripts/run.sh scripts/exp_nested.py --split "$SPLIT" --regions "$r" --no-baselines > "results/ablation_${SPLIT}_${r}.log" 2>&1
done
for k in 16 256; do
  bash scripts/run.sh scripts/exp_nested.py --split "$SPLIT" --regions metis --k "$k" --no-baselines > "results/ablation_${SPLIT}_metis${k}.log" 2>&1
done
echo ablation done
