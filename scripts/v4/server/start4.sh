#!/usr/bin/env bash
# Start round 2 in the tmux session "nna_v4". Re-running resumes.
set -euo pipefail
L="$HOME/nna_v4/repo/results/v4"; mkdir -p "$L"
tmux has-session -t nna_v4 2>/dev/null || tmux new-session -d -s nna_v4 -n idle
for lane in medium hi-large li-large gentex-0 gentex-1; do
  tmux new-window -d -t nna_v4 -n "$lane" "bash $HOME/nna_v4/repo/scripts/v4/server/lane4.sh $lane 2>&1 | tee -a $L/lane_r2_$lane.log"
done
tmux list-windows -t nna_v4 | cut -c1-40
