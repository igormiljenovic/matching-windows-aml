#!/usr/bin/env bash
# E0 (docs/PLAN_v4.md): rerun the frozen v2 detector with validation scores saved, for v4 development.
# Output goes to results/exp_ensemble/<dataset>_metis64_R20_e0; the frozen outputs are not touched.
# Same arguments as the frozen runs (fans on). --final only satisfies the label guard: the labels of these
# datasets have already been seen. Finished datasets are skipped, so the script can simply be restarted.
# Usage: bash scripts/v4/e0_val_scores.sh [DATASET ...]
set -uo pipefail
cd "$(dirname "$0")/../.."
LOG=results/v4/e0/logs; mkdir -p "$LOG"
for d in ${*:-Tide-HI TransXion HI-Small LI-Small Tide-LI SAML-D HI-Medium LI-Medium}; do
  if [ -f "results/exp_ensemble/${d}_metis64_R20_e0/scores_val.parquet" ]; then echo "skip $d"; continue; fi
  echo "[$(date '+%F %H:%M')] $d"
  bash scripts/run.sh scripts/exp_ensemble.py --dataset "$d" --final --regions metis --members 20 --tag _e0 --save-val \
    > "$LOG/$d.log" 2>&1
  rc=$?
  echo "[$(date '+%F %H:%M')] $d exit $rc"
  [ $rc -eq 0 ] || echo "FAILED $d (see $LOG/$d.log)"
done
echo "[$(date '+%F %H:%M')] e0 done"
