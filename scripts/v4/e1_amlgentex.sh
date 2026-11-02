#!/usr/bin/env bash
# E1 (docs/PLAN_v4.md): why is recall on AMLGentex below chance, and is the win of MIDAS-R real?
# The template configuration (10k accounts) in two versions that differ only in the order within a daily step.
# Usage: bash scripts/v4/e1_amlgentex.sh [SEED ...]
set -uo pipefail
cd "$(dirname "$0")/../.."
LOG=results/v4/e1/logs; mkdir -p "$LOG"
for SEED in ${*:-0}; do
  N="e1-10k-s$SEED"
  bash scripts/v4/generate_amlgentex.sh "$N" "$SEED" 1 > "$LOG/$N.generate.log" 2>&1 || { echo "FAILED generate $N"; continue; }
  bash scripts/run.sh -c "from nna.data import adapters as a; g=a.amlgentex('$N'); s=a.amlgentex('$N', order='shuffled', out_name='$N-shuf'); print('$N', g.shape, float(g['label'].mean()), s.shape)"
  for D in "AMLGentex-$N" "AMLGentex-$N-shuf"; do
    echo "[$(date '+%F %H:%M')] $D"
    bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --final --lean > "$LOG/$D.nested.log" 2>&1 || echo "FAILED nested $D"
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans > "$LOG/$D.ensemble.log" 2>&1 || echo "FAILED ensemble $D"
  done
done
echo "[$(date '+%F %H:%M')] e1 done"
