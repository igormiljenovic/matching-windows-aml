#!/usr/bin/env bash
# E11, round 2 (docs/PLAN_v4.md): v2 and the channels with longer windows on the datasets of the laptop, validation only.
# Usage: bash scripts/v4/e11_round2.sh W [W ...]   (finished runs are skipped, the script can be restarted)
set -uo pipefail
cd "$(dirname "$0")/../.."
LOG=results/v4/e11/logs; mkdir -p "$LOG"
for d in HI-Small-f6 LI-Small-f6 HI-Small LI-Small TransXion SAML-D Tide-HI Tide-LI; do
  final="--final"; case "$d" in *-f6) final="" ;; esac
  for w in "$@"; do
    if [ ! -f "results/exp_ensemble/${d}_metis64_R20_w$w/scores_val.parquet" ]; then
      echo "[$(date '+%F %H:%M')] $d w$w"
      bash scripts/run.sh scripts/exp_ensemble.py --dataset "$d" $final --regions metis --members 20 --no-fans --save-val --window-hours "$w" --tag "_w$w" > "$LOG/$d.w$w.log" 2>&1 || echo "FAILED $d w$w"
    fi
    if [ ! -f "results/exp_nested/${d}_metis64_w$w/scores.parquet" ]; then
      echo "[$(date '+%F %H:%M')] nested $d w$w"
      bash scripts/run.sh scripts/exp_nested.py --dataset "$d" $final --lean --no-baselines --no-fans --window-hours "$w" > "$LOG/$d.nested.w$w.log" 2>&1 || echo "FAILED nested $d w$w"
    fi
  done
  bash scripts/run.sh scripts/v4/e11_rows.py "$d" "$@" > "$LOG/$d.rows.log" 2>&1 || echo "FAILED rows $d"
done
bash scripts/run.sh scripts/v4/e11_report.py > "$LOG/report.log" 2>&1 || echo "FAILED report"
echo "[$(date '+%F %H:%M')] e11 round 2 on the laptop done"
