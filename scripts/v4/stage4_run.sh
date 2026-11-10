#!/usr/bin/env bash
# Stage 4 of docs/PREREGISTRATION_STAGE4.md: generate the twelve Tide datasets, seal their labels, run the detector at 48 h and 288 h,
# the channels of the fused ranking and the matching baseline. Labels are not read here. Finished steps are skipped, so the script can
# simply be restarted. The same commands as scripts/v4/tide_fresh.sh (stage 3), without the 96 h window.
# Usage (from the repository root, in WSL): bash scripts/v4/stage4_run.sh [generate|run|all]
set -uo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"; GEN=~/ext/Tide; PY=~/venvs/tide/bin/python
RAW="${RAW:-$HOME/stage4_raw}"  # raw generator output on the WSL disk (the Windows disk is nearly full)
L=results/v4/stage4/logs; mkdir -p "$L"
SEEDS="${SEEDS:-202 203 204}"
SETS=""; for S in $SEEDS; do SETS="$SETS Tide-HI-s$S Tide-LI-s$S Tide-HI-slow-s$S Tide-LI-slow-s$S"; done
say() { echo "[$(date '+%F %H:%M')] $*"; }

generate() {  # generate <name>
  local name=$1 seed=${1##*-s}
  local base=graph.yaml out="$RAW/$name" run
  [ -f "$out/generated_patterns.json" ] && { say "skip generation of $name"; return 0; }
  case "$name" in *HI*) base=graph_HI.yaml ;; esac
  run=$(mktemp -d); cp -r "$GEN/configs" "$run/configs"; mkdir -p "$out"
  sed -i "s/^random_seed: .*/random_seed: $seed/" "$run/configs/$base"
  grep -q "^random_seed: $seed" "$run/configs/$base" || { echo "seed not set"; return 1; }
  case "$name" in *slow*)
    sed -i -E "s/hop_delay_hours: \[1, 48\]/hop_delay_hours: [6, 288]/" "$run/configs/$base"
    sed -i -E "s/inflow_to_withdrawal_delay: \[1, 24\]/inflow_to_withdrawal_delay: [6, 144]/; s/international_delay_days: \[1, 7\]/international_delay_days: [6, 42]/; s/transfer_delay_hours: \[1, 8\]/transfer_delay_hours: [6, 48]/" "$run/configs/patterns.yaml"
    grep -q "hop_delay_hours: \[6, 288\]" "$run/configs/$base" && grep -q "transfer_delay_hours: \[6, 48\]" "$run/configs/patterns.yaml" || { echo "delays not set"; return 1; } ;;
  esac
  say "generating $name from $base, seed $seed"
  (cd "$run" && "$PY" "$GEN/main.py" --config "configs/$base" --output-dir "$out") > "$L/gen_$name.log" 2>&1 || { say "FAILED generation of $name"; return 1; }
  rm -rf "$run"; rm -f "$out/generated_nodes.csv" "$out/generated_edges.csv"
  say "generated $name"
}

seal() {  # seal <name>: labels go to a separate file, the stream keeps label 0
  local name=$1
  [ -f "data/processed/fresh_tx_$name.parquet" ] && return 0
  bash scripts/run.sh -c "from pathlib import Path; from nna.data import adapters as a; d = a.tide_generated('$name', Path('$RAW/$name')); print(d.shape, int(d['label'].sum()), d['t'].min(), d['t'].max())" > "$L/seal_$name.log" 2>&1 || { say "FAILED seal of $name"; return 1; }
  tail -n 1 "$L/seal_$name.log"
}

runs() {  # runs <dataset>
  local D="F-$1"
  [ -f "results/exp_ensemble/${D}_metis64_R20_e0/scores_test.parquet" ] || { say "$D 48 h"; bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --tag _e0 --save-val > "$L/e0_$D.log" 2>&1 || say "FAILED e0 $D"; }
  [ -f "results/v3/struct/${D}_metis.parquet" ] || { say "$D structure"; bash scripts/run.sh scripts/v3/run_struct.py --dataset "$D" --null metis --members 20 > "$L/struct_$D.log" 2>&1 || say "FAILED struct $D"; }
  [ -f "results/exp_nested/${D}_metis64_w48/scores.parquet" ] || { say "$D channels"; bash scripts/run.sh scripts/exp_nested.py --dataset "$D" --final --lean > "$L/nested_$D.log" 2>&1 || say "FAILED nested $D"; }
  [ -f "results/exp_ensemble/${D}_metis64_R20_w288/scores_test.parquet" ] || { say "$D 288 h"; bash scripts/run.sh scripts/exp_ensemble.py --dataset "$D" --final --regions metis --members 20 --no-fans --save-val --window-hours 288 --tag "_w288" > "$L/w288_$D.log" 2>&1 || say "FAILED w288 $D"; }
  [ -f "results/v4/stage4/match/$D.parquet" ] || { say "$D matching"; bash scripts/run.sh scripts/v4/stage4_match.py "$D" > "$L/match_$D.log" 2>&1 || say "FAILED match $D"; }
}

case "${1:-all}" in
  generate) for S in $SETS; do generate "$S"; done ;;
  run) for S in $SETS; do seal "$S" && runs "$S"; done ;;
  all) for S in $SETS; do generate "$S" && seal "$S" && runs "$S"; done ;;
esac
say "stage4 ${1:-all} finished"
