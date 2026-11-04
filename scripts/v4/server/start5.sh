#!/usr/bin/env bash
# Start round 3 in the tmux session "nna_v4". Re-running resumes, and a lane that is still running is left alone.
set -euo pipefail
R="$HOME/nna_v4/repo/scripts/v4/server/lane5.sh"
L="$HOME/nna_v4/repo/results/v4"; mkdir -p "$L"
tmux has-session -t nna_v4 2>/dev/null || tmux new-session -d -s nna_v4 -n idle
for lane in medium HI-Large LI-Large tide-hi tide-li; do
  if tmux list-windows -t nna_v4 -F '#W' | grep -qx "$lane"; then echo "already running: $lane"; continue; fi
  tmux new-window -d -t nna_v4 -n "$lane" "bash $R $lane 2>&1 | tee -a $L/lane_r3_$lane.log"
done
sleep 2
tmux list-windows -t nna_v4 | cut -c1-40
