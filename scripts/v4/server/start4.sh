#!/usr/bin/env bash
# Start round 2 in the tmux session "nna_v4". Re-running resumes, and a lane that is still running is left alone.
# If the first version of the lanes already runs (windows 288 and 672 only), this adds only the window of 96 h.
set -euo pipefail
R="$HOME/nna_v4/repo/scripts/v4/server/lane4.sh"
L="$HOME/nna_v4/repo/results/v4"; mkdir -p "$L"
tmux has-session -t nna_v4 2>/dev/null || tmux new-session -d -s nna_v4 -n idle
start() {  # start <lane> <windows or nothing>
  if tmux list-windows -t nna_v4 -F '#W' | grep -qx "$1"; then echo "already running: $1"; return 0; fi
  tmux new-window -d -t nna_v4 -n "$1" "WINDOWS='$2' bash $R $1 2>&1 | tee -a $L/lane_r2_$1.log"
}
if grep -qs "windows 288 672" "$L"/lane_r2_*.log; then
  echo "the first version of the lanes was started: adding the window of 96 h"
  for lane in add96-medium add96-large add96-gentex; do start "$lane" 96; done
else
  for lane in medium hi-large li-large gentex-0 gentex-1; do start "$lane" "96 288 672"; done
fi
sleep 2
start rows "96 288 672"
tmux list-windows -t nna_v4 | cut -c1-40
