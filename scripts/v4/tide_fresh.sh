#!/usr/bin/env bash
# Fresh Tide datasets of docs/PREREGISTRATION_TIDE.md: generate, seal the labels, run the detector with its windows and the channels of the fusions.
# Labels are not read here. Finished steps are skipped, so the script can simply be restarted.
# Usage (from the repository root, in WSL): bash scripts/v4/tide_fresh.sh [generate|run|all]
set -uo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"; GEN=~/ext/Tide; PY=~/venvs/tide/bin/python; SEED=201
L=results/v4/tide_fresh/logs; mkdir -p "$L"
SETS="${SETS:-Tide-HI-s201 Tide-LI-s201 Tide-HI-slow-s201 Tide-LI-slow-s201}"
say() { echo "[$(date '+%F %H:%M')] $*"; }

generate() {  # generate <name>
  local name=$1
  local base=graph.yaml out="$ROOT/data/raw/tide_fresh/$name" run
  [ -f "$out/generated_patterns.json" ] && { say "skip generation of $name"; return 0; }
  case "$name" in *HI*) base=graph_HI.yaml ;; esac
  run=$(mktemp -d); cp -r "$GEN/configs" "$run/configs"; mkdir -p "$out"
  sed -i "s/^random_seed: .*/random_seed: $SEED/" "$run/configs/$base"
  grep -q "^random_seed: $SEED" "$run/configs/$base" || { echo "seed not set"; return 1; }
  case "$name" in *slow*)
    sed -i -E "s/hop_delay_hours: \[1, 48\]/hop_delay_hours: [6, 288]/" "$run/configs/$base"
    sed -i -E "s/inflow_to_withdrawal_delay: \[1, 24\]/inflow_to_withdrawal_delay: [6, 144]/; s/international_delay_days: \[1, 7\]/international_delay_days: [6, 42]/; s/transfer_delay_hours: \[1, 8\]/transfer_delay_hours: [6, 48]/" "$run/configs/patterns.yaml"
    grep -q "hop_delay_hours: \[6, 288\]" "$run/configs/$base" && grep -q "transfer_delay_hours: \[6, 48\]" "$run/configs/patterns.yaml" || { echo "delays not set"; return 1; } ;;
  esac
  say "generating $name from $base"
  (cd "$run" && "$PY" "$GEN/main.py" --config "configs/$base" --output-dir "$out") > "$L/gen_$name.log" 2>&1 || { say "FAILED generation of $name"; return 1; }
  rm -rf "$run"; rm -f "$out/generated_nodes.csv" "$out/generated_edges.csv"
  say "generated $name"
}

seal() {  # seal <name>: labels go to a separate file, the stream keeps label 0
  local name=$1
  [ -f "data/processed/fresh_tx_$name.parquet" ] && return 0
  bash scripts/run.sh -c "from pathlib import Path; from nna.data import adapters as a; d = a.tide_generated('$name', Path('data/raw/tide_fresh/$name')); print(d.shape, int(d['label'].sum()), d['t'].min(), d['t'].max())" > "$L/seal_$name.log" 2>&1 || { say "FAILED seal of $name"; return 1; }
  tail -n 1 "$L/seal_$name.log"
}

runs() {  # runs <dataset>: the same commands as for the seen datasets
  local D="F-$1" W
  [ -f "results/exp_ensemble/${D}_metis64_R20_e0/scores_test.parquet" ] || { say "$D 48 h"; bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --tag _e0 --save-val > "$L/e0_$D.log" 2>&1 || say "FAILED e0 $D"; }
  [ -f "results/v3/struct/${D}_metis.parquet" ] || { say "$D structure"; bash scripts/run.sh scripts/v3/run_struct.py --dataset "$D" --null metis --members 20 > "$L/struct_$D.log" 2>&1 || say "FAILED struct $D"; }
  [ -f "results/exp_nested/${D}_metis64_w48/scores.parquet" ] || { say "$D channels"; bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --final --lean > "$L/nested_$D.log" 2>&1 || say "FAILED nested $D"; }
  for W in 96 288; do
    [ -f "results/exp_ensemble/${D}_metis64_R20_w$W/scores_test.parquet" ] || { say "$D $W h"; bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --save-val --window-hours "$W" --tag "_w$W" > "$L/w${W}_$D.log" 2>&1 || say "FAILED w$W $D"; }
  done
}

case "${1:-all}" in
  generate) for S in $SETS; do generate "$S"; done ;;
  run) for S in $SETS; do seal "$S" && runs "$S"; done ;;
  all) for S in $SETS; do generate "$S" && seal "$S" && runs "$S"; done ;;
esac
say "tide_fresh ${1:-all} finished"
