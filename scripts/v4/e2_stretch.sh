#!/usr/bin/env bash
# E2 (docs/PLAN_v4.md): tempo intervention, v2 and the structural part on each stretched dataset.
# Usage: bash scripts/v4/e2_stretch.sh DATASET F [F ...]   (finished steps are skipped, the script can be restarted)
set -uo pipefail
cd "$(dirname "$0")/../.."
LOG=results/v4/e2/logs; mkdir -p "$LOG"
D=$1; shift
for F in "$@"; do
  TAG="f${F/./p}"; N="$D-$TAG"
  echo "[$(date '+%F %H:%M')] $N"
  [ -f "data/processed/stretch_${D}_${TAG}.parquet" ] || bash scripts/run.sh scripts/v4/exp_stretch.py "$D" "$F" > "$LOG/$N.stretch.log" 2>&1 || { echo "FAILED stretch $N"; continue; }
  [ -f "results/exp_ensemble/${N}_metis64_R20/scores_val.parquet" ] || bash scripts/run.sh scripts/exp_ensemble.py --dataset "$N" --regions metis --members 20 --no-fans --save-val > "$LOG/$N.ensemble.log" 2>&1 || { echo "FAILED ensemble $N"; continue; }
  [ -f "results/v4/e2/struct/${N}_metis.parquet" ] || bash scripts/run.sh scripts/v3/run_struct.py --dataset "$N" --null metis --members 20 --out results/v4/e2/struct > "$LOG/$N.struct.log" 2>&1 || echo "FAILED struct $N"
done
echo "[$(date '+%F %H:%M')] e2 $D done"
