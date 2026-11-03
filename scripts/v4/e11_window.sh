#!/usr/bin/env bash
# E11 (docs/PLAN_v4.md): frozen v2 with a longer window, validation only, and the channels of E10 on the stretched datasets.
# Usage: bash scripts/v4/e11_window.sh   (finished runs are skipped, the script can be restarted)
set -uo pipefail
cd "$(dirname "$0")/../.."
LOG=results/v4/e11/logs; mkdir -p "$LOG"
one() {  # one <dataset> <window hours>
  local d=$1 w=$2 final=""
  case "$d" in *-f6) ;; *) final="--final" ;; esac
  if [ -f "results/exp_ensemble/${d}_metis64_R20_w$w/scores_val.parquet" ]; then echo "skip $d w$w"; return; fi
  echo "[$(date '+%F %H:%M')] $d w$w"
  bash scripts/run.sh scripts/exp_ensemble.py --dataset "$d" $final --regions metis --members 20 --no-fans --save-val --window-hours "$w" --tag "_w$w" > "$LOG/$d.w$w.log" 2>&1 || echo "FAILED $d w$w"
}
for d in HI-Small-f6 LI-Small-f6; do one "$d" 288; done
for d in HI-Small-f6 LI-Small-f6; do
  if [ -f "results/exp_nested/${d}_metis64_w48/scores.parquet" ]; then echo "skip nested $d"; continue; fi
  echo "[$(date '+%F %H:%M')] nested $d"
  bash scripts/run.sh scripts/exp_nested.py --dataset "$d" --lean > "$LOG/$d.nested.log" 2>&1 || echo "FAILED nested $d"
done
bash scripts/run.sh scripts/v4/e10_fusion.py --suffix _f6 HI-Small-f6 LI-Small-f6 > "$LOG/e10_f6.log" 2>&1 || echo "FAILED e10"
for d in HI-Small LI-Small; do one "$d" 288; done
for d in HI-Small-f6 LI-Small-f6 HI-Small LI-Small; do one "$d" 96; done
bash scripts/run.sh scripts/v4/e11_report.py > "$LOG/report.log" 2>&1 || echo "FAILED report"
echo "[$(date '+%F %H:%M')] e11 done"
