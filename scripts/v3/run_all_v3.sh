#!/usr/bin/env bash
# v3 evaluation: frozen v2 detector + structural comparison (nna.scoring.structural), run once per dataset.
#
# Every step is a separate process (memory is returned between steps), steps whose output exists are
# skipped (the run resumes after a crash or shutdown), and used memory is sampled every 15 s into
# results/v3/logs/<dataset>_<step>.mem with the peak printed after the step. A step is not started while
# less than MIN_FREE_MB of memory is available.
#
# Usage (from Windows):  wsl -d Debian -- bash scripts/v3/run_all_v3.sh [DATASET ...]
#   default order: new held-out data first (IBM Large segments, AMLGentex, if prepared), then the 11 datasets
#   of the paper (seen; their v2 outputs already exist, so only the structural part runs there).
set -uo pipefail
cd "$(dirname "$0")/../.."
LOG=results/v3/logs; mkdir -p "$LOG"
MIN_FREE_MB=${MIN_FREE_MB:-12000}
MEMBERS=${MEMBERS:-20}

wait_memory() {
  while true; do
    free_mb=$(free -m | awk '/Mem:/{print $7}')
    [ "$free_mb" -ge "$MIN_FREE_MB" ] && return
    echo "  waiting: only ${free_mb} MB available (need ${MIN_FREE_MB})"; sleep 60
  done
}

step() {  # step <dataset> <name> <done-file> <command...>
  local d=$1 name=$2 done=$3; shift 3
  if [ -e "$done" ]; then echo "  skip $name ($done exists)"; return 0; fi
  wait_memory
  echo "[$(date +%H:%M)] $d: $name"
  ( while sleep 15; do free -m | awk '/Mem:/{print $3}'; done ) > "$LOG/${d}_${name}.mem" & local mon=$!
  "$@" > "$LOG/${d}_${name}.log" 2>&1; local rc=$?
  kill $mon 2>/dev/null
  echo "  $name exit $rc, peak used $(sort -n "$LOG/${d}_${name}.mem" | tail -1) MB"
  [ $rc -eq 0 ] || echo "FAILED $d $name (see $LOG/${d}_${name}.log)"
  return $rc
}

run_dataset() {
  local d=$1
  echo "== $d"
  # v2 detector and baselines (already present for the 11 datasets of the paper)
  step "$d" nested "results/exp_nested/${d}_metis64_w48/scores.parquet" \
    bash scripts/run.sh scripts/exp_nested.py --dataset "$d" --final --lean || return
  step "$d" v2_metis "results/exp_ensemble/${d}_metis64_R20/scores_test.parquet" \
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$d" --final --regions metis --members 20 --no-fans || return
  step "$d" v2_flat "results/exp_ensemble/${d}_flat_R20/scores_test.parquet" \
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$d" --final --regions flat --members 20 --no-fans || return
  step "$d" flowscope "results/exp_flowscope/${d}/scores.parquet" \
    bash scripts/run.sh scripts/exp_flowscope.py --dataset "$d" --final  # optional baseline: failure does not stop v3
  # structural part of v3
  step "$d" struct_metis "results/v3/struct/${d}_metis.parquet" \
    bash scripts/run.sh scripts/v3/run_struct.py --dataset "$d" --null metis --members "$MEMBERS" || return
  step "$d" struct_flat "results/v3/struct/${d}_flat.parquet" \
    bash scripts/run.sh scripts/v3/run_struct.py --dataset "$d" --null flat --members "$MEMBERS" || return
  step "$d" evaluate "results/v3/eval/${d}.json" \
    bash scripts/run.sh scripts/v3/evaluate_v3.py --dataset "$d" --final
}

if [ $# -gt 0 ]; then
  DATASETS="$*"
else
  NEW=$(bash scripts/run.sh -c "from nna.data import registry; print(' '.join(d for d in registry.DATASETS if '-Large-s' in d or d.startswith('AMLGentex')))")
  DATASETS="$NEW HI-Medium LI-Medium ETH-Phishing HI-Small LI-Small TransXion SAML-D Tide-HI Tide-LI PaySim Elliptic"
fi
echo "datasets: $DATASETS"
for d in $DATASETS; do run_dataset "$d"; done
bash scripts/run.sh scripts/v3/report_v3.py
echo "[$(date +%H:%M)] all done"
