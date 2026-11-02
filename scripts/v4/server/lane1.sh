#!/usr/bin/env bash
# Round 1 on the server (docs/PLAN_v4.md, section 10.2). Usage: bash ~/nna_v4/repo/scripts/v4/server/lane1.sh e9|eth|hi|li|hi-fast
#   e9       HI-Small rerun, to compare with the laptop (E9)
#   eth      Ethereum window and the activity of the labelled addresses (E6)
#   hi, li   whole Large split: v2 and the structural part (E3); also leaves the 16-day segments for round 2
#   hi-fast  whole HI-Large with attempts sped up six times, v2 only (E3b)
# Finished steps are skipped, so a lane can simply be restarted. Steps on whole splits run one at a time: their memory
# is only estimated (up to about 150 GB each), and the peak of every step goes to results/v4/logs/<step>.mem.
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
heavy() { flock results/v4/heavy.lock "$@"; }  # one step on a whole split at a time
whole() {  # whole <split>
  local S=$1
  run "prepare_$S" "data/processed/ibm_${S}_segments.json" bash scripts/v3/prepare_large.sh "$S" || return 1
  run "full_$S" "data/processed/ibm_${S}_full.parquet" bash scripts/run.sh scripts/v4/e3_prepare.py "$S" || return 1
  run "v2_$S-full" "results/exp_ensemble/$S-full_metis64_R20/scores_val.parquet" \
    heavy bash scripts/run.sh scripts/exp_ensemble.py --dataset "$S-full" --final --regions metis --members 20 --no-fans --save-val || return 1
  run "struct_$S-full" "results/v4/e3/struct/$S-full_metis.parquet" \
    heavy bash scripts/run.sh scripts/v3/run_struct.py --dataset "$S-full" --null metis --members 20 --out results/v4/e3/struct
}
echo "[$(date '+%F %H:%M')] lane $1 at $(git log --oneline -1 | cut -c1-7)"
case "$1" in
  e9)
    run v2_e9 "results/exp_ensemble/HI-Small_metis64_R20_e9/scores_val.parquet" \
      bash scripts/run.sh scripts/exp_ensemble.py --dataset HI-Small --final --regions metis --members 20 --tag _e9 --save-val ;;
  eth)
    run download_eth "data/raw/eth_stream/tx_2019-02-11.parquet" bash scripts/v4/download_eth.sh 2018-11-04 2019-02-12 || exit 1
    run eth_activity results/v4/e6/eth_activity.json bash scripts/run.sh scripts/v4/e6_eth_activity.py "$N/stage/cryptopia_label.csv" data/raw/eth_stream/tx_*.parquet ;;
  hi) whole HI-Large ;;
  li) whole LI-Large ;;
  hi-fast)
    while [ ! -f data/processed/ibm_HI-Large_full.parquet ]; do sleep 120; done
    run stretch_fast "data/processed/stretch_HI-Large-full_f0p1667.parquet" heavy bash scripts/run.sh scripts/v4/exp_stretch.py HI-Large-full 0.1667 || exit 1
    run v2_fast "results/exp_ensemble/HI-Large-full-f0p1667_metis64_R20/scores_val.parquet" \
      heavy bash scripts/run.sh scripts/exp_ensemble.py --dataset HI-Large-full-f0p1667 --regions metis --members 20 --no-fans --save-val ;;
esac
echo "[$(date '+%F %H:%M')] lane $1 finished"
