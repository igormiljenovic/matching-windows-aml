#!/usr/bin/env bash
# Start the four lanes in one tmux session "nna_v3" (survives SSH disconnects). Re-running resumes.
set -euo pipefail
L="$HOME/nna_v3/repo/results/v3"; mkdir -p "$L"
first=1
for lane in paper hi-large li-large amlgentex; do
  cmd="bash $HOME/nna_v3/stage/lane.sh $lane 2>&1 | tee -a $L/lane_$lane.log"
  if [ $first = 1 ]; then tmux new-session -d -s nna_v3 -n "$lane" "$cmd"; first=0
  else tmux new-window -t nna_v3 -n "$lane" "$cmd"; fi
done
tmux list-windows -t nna_v3
