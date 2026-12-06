#!/usr/bin/env bash
# Stage 6 of docs/PREREGISTRATION_STAGE6.md: generate the twelve Tide datasets of seeds 401-403 (normal and slowed, HI and LI)
# with the generator settings of stage 4, seal their labels, and run the comparison methods at 48 h and 288 h.
# Labels are not read here. Finished steps are skipped, so the script can simply be restarted.
# Usage (from the repository root, in WSL): bash scripts/v6/stage6_run.sh [generate|run|all]
set -uo pipefail
cd "$(dirname "$0")/../.."
L=results/v6/logs; mkdir -p "$L"
export SEEDS="${SEEDS:-401 402 403}"
export RAW="${RAW:-$HOME/stage6_raw}"
SETS=""; for S in $SEEDS; do SETS="$SETS Tide-HI-s$S Tide-LI-s$S Tide-HI-slow-s$S Tide-LI-slow-s$S"; done
say() { echo "[$(date '+%F %H:%M')] $*"; }

# generate and seal exactly as in stage 4 (same configurations, same slowing of the four delay ranges)
eval "$(sed -n '/^generate() {/,/^}/p; /^seal() {/,/^}/p' scripts/v4/stage4_run.sh)"
GEN=~/ext/Tide; PY=~/venvs/tide/bin/python

runs() {  # runs <dataset>
  local D="F-$1"
  [ -f "results/v6/monlad/$D.parquet" ] || { say "$D monlad"; bash scripts/run.sh scripts/v6/monlad_run.py "$D" > "$L/monlad_$D.log" 2>&1 || say "FAILED monlad $D"; }
  [ -f "results/v6/fastman/$D.parquet" ] || { say "$D fastman"; bash scripts/run.sh scripts/v6/fastman_run.py "$D" > "$L/fastman_$D.log" 2>&1 || say "FAILED fastman $D"; }
}

case "${1:-all}" in
  generate) for S in $SETS; do generate "$S"; done ;;
  run) for S in $SETS; do seal "$S" && runs "$S"; done ;;
  all) for S in $SETS; do generate "$S" && seal "$S" && runs "$S"; done ;;
esac
say "stage6 ${1:-all} finished"
