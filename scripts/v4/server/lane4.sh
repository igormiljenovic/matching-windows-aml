#!/usr/bin/env bash
# Round 2 on the server (docs/PLAN_v4.md, E11 and the gate N1-N4), validation only.
# Usage: bash ~/nna_v4/repo/scripts/v4/server/lane4.sh medium|hi-large|li-large|gentex-0|gentex-1
# Only small reports go back to the laptop. Finished steps are skipped, so a lane can simply be restarted.
set -uo pipefail
N="$HOME/nna_v4"
export HOME="$N/home" UV_CACHE_DIR="$N/uv-cache"
cd "$N/repo"; L=results/v4/logs; mkdir -p "$L" results/v4/e11
WINDOWS="${WINDOWS:-288 672}"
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
windows() {  # windows <dataset> <--final or nothing>: v2 and the channels at each longer window, then the rows
  local D=$1 F=$2 W
  for W in $WINDOWS; do
    run "v2w${W}_$D" "results/exp_ensemble/${D}_metis64_R20_w$W/scores_val.parquet" \
      bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" $F --regions metis --members 20 --no-fans --save-val --window-hours "$W" --tag "_w$W"
    run "nestedw${W}_$D" "results/exp_nested/${D}_metis64_w$W/scores.parquet" \
      bash scripts/run.sh scripts/exp_nested.py --dataset "$D" $F --lean --no-baselines --no-fans --window-hours "$W"
  done
  run "rows_$D" "results/v4/e11/rows_$D.json" bash scripts/run.sh scripts/v4/e11_rows.py "$D" $WINDOWS
}
fusion() {  # fusion <dataset> <--final or nothing>: the channels at 48 h and E10; one at a time, the fan part is the largest step
  local D=$1 F=$2
  run "nested_$D" "results/exp_nested/${D}_metis64_w48/scores.parquet" flock results/v4/fans.lock bash scripts/run.sh scripts/exp_nested.py --dataset "$D" $F --lean
  run "e10_$D" "results/v4/e10/fusion_$D.json" bash scripts/run.sh scripts/v4/e10_fusion.py --suffix "_$D" "$D"
}
gentex() {  # gentex <seed>: the same 100k configuration as in v3, in random order within a step (E1)
  local S=$1 G="100k-s$S" D="AMLGentex-100k-s$S-shuf"
  run "gen_$G" "data/raw/amlgentex/$G/tx_log.parquet" bash scripts/v4/generate_amlgentex.sh "$G" "$S" 10 || return 1
  run "adapter_$G" "data/processed/amlgentex_$G-shuf.parquet" bash scripts/run.sh -c "from nna.data import adapters as a; d = a.amlgentex('$G', order='shuffled', out_name='$G-shuf'); print(d.shape, float(d['label'].mean()))" || return 1
  run "e0_$D" "results/exp_ensemble/${D}_metis64_R20_e0/scores_val.parquet" bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --tag _e0 --save-val
  run "struct_$D" "results/v3/struct/${D}_metis.parquet" bash scripts/run.sh scripts/v3/run_struct.py --dataset "$D" --null metis --members 20
  fusion "$D" --final
  windows "$D" --final
}
echo "[$(date '+%F %H:%M')] lane4 $1 at $(git log --oneline -1 | cut -c1-7), windows $WINDOWS"
case "$1" in
  medium)
    for D in HI-Medium-f6 LI-Medium-f6; do fusion "$D" ""; windows "$D" ""; done
    for D in HI-Medium LI-Medium; do windows "$D" --final; done ;;
  hi-large) windows HI-Large-full --final; fusion HI-Large-full --final ;;
  li-large) windows LI-Large-full --final; fusion LI-Large-full --final ;;
  gentex-0) gentex 0 ;;
  gentex-1) gentex 1 ;;
esac
echo "[$(date '+%F %H:%M')] lane4 $1 finished"
