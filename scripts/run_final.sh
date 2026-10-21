#!/usr/bin/env bash
# Final frozen benchmark (configuration tag frozen-v1). Held-out datasets are evaluated exactly once.
set -uo pipefail
cd "$(dirname "$0")/.."
LOG=results/final; mkdir -p "$LOG"
DATASETS="${*:-ETH-Phishing HI-Medium LI-Medium PaySim Elliptic HI-Small LI-Small TransXion SAML-D Tide-HI Tide-LI}"
for D in $DATASETS; do
  echo "[$(date +%H:%M)] $D"
  bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --final --lean > "$LOG/${D}_nested.log" 2>&1 || echo "FAILED nested $D"
  for r in metis flat hash; do
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions "$r" --members 20 \
      > "$LOG/${D}_ensemble_${r}.log" 2>&1 || echo "FAILED ensemble $r $D"
  done
  bash scripts/run.sh scripts/exp_flowscope.py --dataset "$D" --final > "$LOG/${D}_flowscope.log" 2>&1 || echo "FAILED flowscope $D"
done
echo "[$(date +%H:%M)] all done"
