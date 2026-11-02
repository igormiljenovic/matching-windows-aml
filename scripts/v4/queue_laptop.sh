#!/usr/bin/env bash
# The rest of the laptop work of F2, so that it continues without anyone starting it: waits for E0 and for E2 on the
# Small datasets, then E2 on the Medium datasets and E4. Needs no internet. Finished steps are skipped on a restart.
# Usage: bash scripts/v4/queue_laptop.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
while pgrep -f "e0_val_scores.sh|e2_stretch.sh (HI|LI)-Small" > /dev/null; do sleep 60; done
echo "[$(date '+%F %H:%M')] queue starts"
bash scripts/v4/e2_stretch.sh HI-Medium 1 6
bash scripts/v4/e2_stretch.sh LI-Medium 1 6
bash scripts/run.sh scripts/v4/e2_report.py > results/v4/e2/report.txt 2>&1
bash scripts/v4/e4_seeds.sh
echo "[$(date '+%F %H:%M')] queue done"
