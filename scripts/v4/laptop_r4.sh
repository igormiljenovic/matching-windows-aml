#!/usr/bin/env bash
# The mix on the remaining datasets, on the laptop, one job at a time except for the two generators. Exploratory: all of these have been inspected.
# First the controls (PaySim, ETH-Phishing, Elliptic, AMLGentex 10k), which need only the 288 h score; then AMLGentex 100k, generated again
# with the seeds and configuration of round 2, because its data were on the server. Finished steps are skipped, so it can simply be restarted.
# Usage (from the repository root, in WSL): bash scripts/v4/laptop_r4.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
L=results/v4/laptop_r4; mkdir -p "$L/earlier_metrics"
say() { echo "[$(date '+%F %H:%M')] $*"; }
run() {  # run <name> <done-file> <command...>
  local name=$1
  local done=$2
  shift 2
  if [ -e "$done" ]; then say "skip $name"; return 0; fi
  say "$name"
  ( while sleep 15; do free -m | awk '/Mem:/{print $3}'; done ) > "$L/$name.mem" &
  local mon=$!
  "$@" > "$L/$name.log" 2>&1
  local rc=$?
  kill $mon 2>/dev/null
  say "$name exit $rc, peak used on the machine $(sort -n "$L/$name.mem" | tail -n 1) MB"
  [ $rc -eq 0 ] || say "FAILED $name (see $L/$name.log)"
  return $rc
}
w288() {  # w288 <dataset> [--save-val]
  run "w288_$1" "results/exp_ensemble/$1_metis64_R20_w288/scores_test.parquet" \
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$1" --final --regions metis --members 20 --no-fans --window-hours 288 --tag _w288 ${2:-}
}
struct() { run "struct_$1" "results/v3/struct/$1_metis.parquet" bash scripts/run.sh scripts/v3/run_struct.py --dataset "$1" --null metis --members 20; }
keep() {  # keep <dataset> <tag>: metrics of round 2 from the server, to compare the two machines
  local B="$L/earlier_metrics/$1$2"
  [ -d "results/exp_ensemble/$1_metis64_R20$2" ] && [ ! -d "$B" ] && cp -r "results/exp_ensemble/$1_metis64_R20$2" "$B"
  return 0
}
generate() {  # generate <seed>: data of AMLGentex 100k, in random order within a step
  local S=$1
  local G="100k-s$S"
  run "gen_$G" "data/raw/amlgentex/$G/tx_log.parquet" bash scripts/v4/generate_amlgentex.sh "$G" "$S" 10 || return 1
  run "adapter_$G" "data/processed/amlgentex_$G-shuf.parquet" bash scripts/run.sh -c "from nna.data import adapters as a; d = a.amlgentex('$G', order='shuffled', out_name='$G-shuf'); print(d.shape, float(d['label'].mean()))"
}
say "laptop_r4 at $(git log --oneline -1 | cut -c1-7)"
for D in Elliptic AMLGentex-e1-10k-s0 AMLGentex-e1-10k-s0-shuf AMLGentex-e1-10k-s1 AMLGentex-e1-10k-s1-shuf AMLGentex-e1-10k-s2 AMLGentex-e1-10k-s2-shuf ETH-Phishing PaySim; do
  case "$D" in AMLGentex*) struct "$D" ;; esac
  w288 "$D"
done
say "MILESTONE controls finished"
generate 0 &
generate 1 &
wait
say "MILESTONE generation finished"
for S in 0 1; do
  D="AMLGentex-100k-s$S-shuf"
  [ -f "data/processed/amlgentex_100k-s$S-shuf.parquet" ] || { say "FAILED $D: no data"; continue; }
  keep "$D" _e0; keep "$D" _w288
  run "e0_$D" "results/exp_ensemble/${D}_metis64_R20_e0/scores_test.parquet" \
    bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --tag _e0 --save-val
  struct "$D"
  run "nested_$D" "results/exp_nested/${D}_metis64_w48/scores.parquet" bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --final --lean
  w288 "$D" --save-val
done
say "MILESTONE laptop_r4 finished"
