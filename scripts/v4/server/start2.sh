#!/usr/bin/env bash
# Add the lanes of lane2.sh to the tmux session "nna_v4" (the lanes of round 1 keep running). Re-running resumes.
set -euo pipefail
L="$HOME/nna_v4/repo/results/v4"; mkdir -p "$L"
tmux has-session -t nna_v4 2>/dev/null || tmux new-session -d -s nna_v4 -n idle
for lane in HI-Medium LI-Medium e4; do
  tmux new-window -t nna_v4 -n "$lane" "bash $HOME/nna_v4/repo/scripts/v4/server/lane2.sh $lane 2>&1 | tee -a $L/lane_$lane.log"
done
tmux list-windows -t nna_v4
