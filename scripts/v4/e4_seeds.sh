#!/usr/bin/env bash
# E4 (docs/PLAN_v4.md): how much do the seeds of the partition and of the ensemble change frozen v2?
# Two more values of each on the development datasets. Exploratory; the rule is a relative AUPRC change below 10%.
# Usage: bash scripts/v4/e4_seeds.sh   (finished runs are skipped, the script can be restarted)
set -uo pipefail
cd "$(dirname "$0")/../.."
LOG=results/v4/e4/logs; mkdir -p "$LOG"
for d in HI-Small LI-Small TransXion; do
  for spec in "r1 --region-seed 1" "r2 --region-seed 2" "e1 --ensemble-seed 100" "e2 --ensemble-seed 200"; do
    set -- $spec; tag=$1; shift
    if [ -f "results/exp_ensemble/${d}_metis64_R20_${tag}/metrics_test.csv" ]; then echo "skip $d $tag"; continue; fi
    echo "[$(date '+%F %H:%M')] $d $tag"
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$d" --final --regions metis --members 20 --no-fans --tag "_$tag" "$@" > "$LOG/$d.$tag.log" 2>&1 || echo "FAILED $d $tag"
  done
done
# the report needs the frozen metrics, which only the laptop has
[ -f results/exp_ensemble/HI-Small_metis64_R20/metrics_test.csv ] && bash scripts/run.sh scripts/v4/e4_report.py
echo "[$(date '+%F %H:%M')] e4 done"
