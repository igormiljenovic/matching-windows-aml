#!/usr/bin/env bash
# Repair iteration: candidate variants on the six seen datasets (decision on validation periods only).
set -uo pipefail
cd "$(dirname "$0")/.."
for D in HI-Small LI-Small TransXion SAML-D Tide-HI Tide-LI; do
  echo "[$(date +%H:%M)] $D"
  bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --members 20 --tag _repair > "results/repair_${D}.log" 2>&1 || echo "FAILED $D"
done
echo "[$(date +%H:%M)] done"
