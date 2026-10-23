#!/usr/bin/env bash
# ETH-Phishing ensembles with fan components skipped (memory); frozen-v2 primary is unaffected.
set -uo pipefail
cd "$(dirname "$0")/.."
LOG=results/final
for r in metis flat hash; do
  [ -f "results/exp_ensemble/ETH-Phishing_${r/metis/metis64}${r/#hash/64}_R20/scores_test.parquet" ] 2>/dev/null && continue
  echo "[$(date +%H:%M)] ETH-Phishing $r"
  ( while sleep 30; do free -m | awk '/Mem:/{print $3}'; done ) > "$LOG/ETH-Phishing_mem_$r.txt" & MON=$!
  bash scripts/run.sh scripts/exp_ensemble.py --dataset ETH-Phishing --final --regions $r --members 20 --no-fans \
    > "$LOG/ETH-Phishing_ensemble_$r.log" 2>&1 || echo "FAILED ensemble $r ETH-Phishing"
  kill $MON; echo "  peak used MB: $(sort -n "$LOG/ETH-Phishing_mem_$r.txt" | tail -1)"
done
echo "[$(date +%H:%M)] all done"
