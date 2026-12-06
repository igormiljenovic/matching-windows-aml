#!/usr/bin/env bash
# Development runs of stage 6 on the pairs of seed 301 (labels already seen): FaSTMAN-style ranking and MonLAD-W.
# Usage (from the repository root, in WSL): bash scripts/v6/dev_run.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
L=results/v6/logs; mkdir -p "$L"
for d in F-Tide-HI-s301 F-Tide-HI-slow-s301 F-Tide-LI-s301 F-Tide-LI-slow-s301; do
  bash scripts/run.sh scripts/v6/monlad_run.py "$d" > "$L/monlad_$d.log" 2>&1
  bash scripts/run.sh scripts/v6/fastman_run.py "$d" > "$L/fastman_$d.log" 2>&1
done
echo finished > "$L/DEV_DONE"
