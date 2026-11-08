#!/usr/bin/env bash
# Round 3 on the laptop, after the server became unreachable (docs/PREREGISTRATION_TIDE.md, Deviations).
# One job at a time, memory is tight: the four fresh Tide datasets, then the 48 h and 288 h scores of IBM Medium for the mix.
# It does not read labels. Finished steps are skipped, so it can simply be restarted.
# Usage (from the repository root, in WSL): bash scripts/v4/laptop_r3.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
L=results/v4/laptop_r3; mkdir -p "$L/server_metrics"
say() { echo "[$(date '+%F %H:%M')] $*"; }
run() {  # run <name> <done-file> <command...>
  local name=$1
  local done=$2
  shift 2
  if [ -e "$done" ]; then say "skip $name"; return 0; fi
  say "$name"
  ( while sleep 15; do free -m | awk '/Mem:/{print $3}'; done ) > "$L/$name.mem" &
  local mon=$!
  "$@" > "$L/$name.log" 2>&1
  local rc=$?
  kill $mon 2>/dev/null
  say "$name exit $rc, peak used on the machine $(sort -n "$L/$name.mem" | tail -n 1) MB"
  [ $rc -eq 0 ] || say "FAILED $name (see $L/$name.log)"
  return 0
}
say "laptop_r3 at $(git log --oneline -1 | cut -c1-7)"
~/venvs/tide/bin/python -c "import numpy, pandas, faker, networkx, yaml" || { say "FAILED: the Tide environment is incomplete"; exit 1; }
bash scripts/v4/tide_fresh.sh all
for D in HI-Medium LI-Medium; do
  for T in e0 w288; do  # the round 2 metrics from the server, kept before they are rewritten, to compare the two machines
    B="$L/server_metrics/${D}_$T"
    [ -d "$B" ] || cp -r "results/exp_ensemble/${D}_metis64_R20_$T" "$B"
  done
  run "e0_$D" "results/exp_ensemble/${D}_metis64_R20_e0/scores_test.parquet" \
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --tag _e0 --save-val
  run "w288_$D" "results/exp_ensemble/${D}_metis64_R20_w288/scores_test.parquet" \
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --save-val --window-hours 288 --tag _w288
done
say "laptop_r3 finished"
