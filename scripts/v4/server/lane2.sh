#!/usr/bin/env bash
# The rest of F2 on the server, since the laptop ran out of memory. Usage: bash ~/nna_v4/repo/scripts/v4/server/lane2.sh HI-Medium|LI-Medium|e4
#   <split>  E0 (v2 with validation scores), the channels for E10, the structural part, E2 (f = 1, 6), then the analyses E5 and E10
#   e4       the seed study
# Only small reports go back to the laptop. Finished steps are skipped, so a lane can simply be restarted.
set -uo pipefail
N="$HOME/nna_v4"
export HOME="$N/home" UV_CACHE_DIR="$N/uv-cache"
cd "$N/repo"; L=results/v4/logs; mkdir -p "$L"
run() {  # run <name> <done-file> <command...>
  local name=$1 done=$2; shift 2
  if [ -e "$done" ]; then echo "  skip $name"; return 0; fi
  echo "[$(date '+%F %H:%M')] $name"
  ( while sleep 15; do free -m | awk '/Mem:/{print $3}'; done ) > "$L/$name.mem" & local mon=$!
  "$@" > "$L/$name.log" 2>&1; local rc=$?
  kill $mon 2>/dev/null
  echo "[$(date '+%F %H:%M')] $name exit $rc, peak used on the machine $(sort -n "$L/$name.mem" | tail -1) MB"
  [ $rc -eq 0 ] || echo "FAILED $name (see $L/$name.log)"
  return $rc
}
echo "[$(date '+%F %H:%M')] lane2 $1 at $(git log --oneline -1 | cut -c1-7)"
case "$1" in
  HI-Medium|LI-Medium)
    D=$1
    run "e0_$D" "results/exp_ensemble/${D}_metis64_R20_e0/scores_val.parquet" \
      bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --tag _e0 --save-val
    run "nested_$D" "results/exp_nested/${D}_metis64_w48/scores.parquet" bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --final --lean
    run "struct_$D" "results/v3/struct/${D}_metis.parquet" bash scripts/run.sh scripts/v3/run_struct.py --dataset "$D" --null metis --members 20
    bash scripts/v4/e2_stretch.sh "$D" 1 6
    run "e5_$D" "results/v4/e5/v3_tpm_rho0.01_H5_hub50_$D.json" bash scripts/run.sh scripts/v4/e5_prototype.py --datasets "$D" --suffix "_$D"
    run "e10_$D" "results/v4/e10/fusion_$D.json" bash scripts/run.sh scripts/v4/e10_fusion.py --suffix "_$D" "$D"
    run "e2report_$D" "results/v4/e2/report_$D.txt" bash -c "bash scripts/run.sh scripts/v4/e2_report.py > results/v4/e2/report_$D.txt"
    ;;
  e4) bash scripts/v4/e4_seeds.sh ;;
esac
echo "[$(date '+%F %H:%M')] lane2 $1 finished"
