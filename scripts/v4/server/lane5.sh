#!/usr/bin/env bash
# Round 3 on the server (docs/PREREGISTRATION_TIDE.md): the fresh Tide datasets, and on the IBM datasets the channels of the mix, saved.
# Usage: bash ~/nna_v4/repo/scripts/v4/server/lane5.sh medium|HI-Large|LI-Large|tide-hi|tide-li|report
#   report  after the other lanes: the small result files. It reads the sealed Tide labels, so it is run by hand, once.
# Finished steps are skipped, so a lane can simply be restarted.
set -uo pipefail
N="$HOME/nna_v4"
export HOME="$N/home" UV_CACHE_DIR="$N/uv-cache"
cd "$N/repo"; L=results/v4/logs; mkdir -p "$L"
run() {  # run <name> <done-file> <command...>
  local name=$1
  local done=$2
  shift 2
  if [ -e "$done" ]; then echo "  skip $name"; return 0; fi
  echo "[$(date '+%F %H:%M')] $name"
  ( while sleep 15; do free -m | awk '/Mem:/{print $3}'; done ) > "$L/$name.mem" &
  local mon=$!
  "$@" > "$L/$name.log" 2>&1
  local rc=$?
  kill $mon 2>/dev/null
  echo "[$(date '+%F %H:%M')] $name exit $rc, peak used on the machine $(sort -n "$L/$name.mem" | tail -1) MB"
  [ $rc -eq 0 ] || echo "FAILED $name (see $L/$name.log)"
  return $rc
}
windows() {  # windows <dataset>: only the score of the detector; the chain of the mix stays at 48 h
  local D=$1
  local W
  for W in 96 288; do
    run "v2w${W}_$D" "results/exp_ensemble/${D}_metis64_R20_w$W/scores_test.parquet" \
      bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --save-val --window-hours "$W" --tag "_w$W"
  done
}
channels() {  # channels <dataset> <struct folder option or nothing>: the channels at 48 h; one at a time, the fan part is the largest step
  local D=$1
  run "nested_$D" "results/exp_nested/${D}_metis64_w48/scores.parquet" flock results/v4/fans.lock bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --final --lean
  windows "$D"
}
echo "[$(date '+%F %H:%M')] lane5 $1 at $(git log --oneline -1 | cut -c1-7)"
case "$1" in
  medium)
    for D in HI-Medium LI-Medium; do
      [ -f "data/processed/ibm_$D.parquet" ] || { echo "FAILED: data/processed/ibm_$D.parquet is missing"; exit 1; }
      run "e0_$D" "results/exp_ensemble/${D}_metis64_R20_e0/scores_test.parquet" \
        bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --tag _e0 --save-val
      run "struct_$D" "results/v3/struct/${D}_metis.parquet" bash scripts/run.sh scripts/v3/run_struct.py --dataset "$D" --null metis --members 20
      channels "$D"
    done ;;
  HI-Large|LI-Large)
    S=$1
    D="$S-full"
    run "prepare_$S" "data/processed/ibm_${S}_segments.json" bash scripts/v3/prepare_large.sh "$S" || exit 1
    run "full_$S" "data/processed/ibm_${S}_full.parquet" bash scripts/run.sh scripts/v4/e3_prepare.py "$S" || exit 1
    run "v2_$D" "results/exp_ensemble/${D}_metis64_R20/scores_test.parquet" \
      bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --save-val
    run "struct_$D" "results/v4/e3/struct/${D}_metis.parquet" bash scripts/run.sh scripts/v3/run_struct.py --dataset "$D" --null metis --members 20 --out results/v4/e3/struct
    channels "$D" ;;
  tide-hi) SETS="Tide-HI-s201 Tide-HI-slow-s201" bash scripts/v4/tide_fresh.sh all ;;
  tide-li) SETS="Tide-LI-s201 Tide-LI-slow-s201" bash scripts/v4/tide_fresh.sh all ;;
  report)
    run mix_ibm /nonexistent bash scripts/run.sh scripts/v4/mix_eval.py HI-Medium LI-Medium HI-Large-full LI-Large-full
    run tide_eval results/v4/tide_fresh/report.json bash scripts/run.sh scripts/v4/tide_fresh_eval.py ;;
esac
echo "[$(date '+%F %H:%M')] lane5 $1 finished"
