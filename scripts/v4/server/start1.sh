#!/usr/bin/env bash
# Start the lanes of round 1 in one tmux session "nna_v4" (survives SSH disconnects). Re-running resumes.
set -euo pipefail
L="$HOME/nna_v4/repo/results/v4"; mkdir -p "$L"
first=1
for lane in e9 eth hi li hi-fast; do
  cmd="bash $HOME/nna_v4/repo/scripts/v4/server/lane1.sh $lane 2>&1 | tee -a $L/lane_$lane.log"
  if [ $first = 1 ]; then tmux new-session -d -s nna_v4 -n "$lane" "$cmd"; first=0
  else tmux new-window -t nna_v4 -n "$lane" "$cmd"; fi
done
tmux list-windows -t nna_v4
