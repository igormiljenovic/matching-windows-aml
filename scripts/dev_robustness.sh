#!/usr/bin/env bash
# Development datasets: base run plus seed and +-50% parameter sensitivity (criterion K4).
set -euo pipefail
cd "$(dirname "$0")/.."
run() { bash scripts/run.sh scripts/exp_nested.py --no-baselines "$@" > "results/dev_rob_$(echo "$@" | tr ' -' '__').log" 2>&1; }
for D in HI-Small LI-Small TransXion; do
  run --dataset "$D"
  for s in 1 2; do run --dataset "$D" --seed "$s" --tag "_s$s"; done
  run --dataset "$D" --window-hours 24; run --dataset "$D" --window-hours 72
  run --dataset "$D" --kappa 25 --tag _k25; run --dataset "$D" --kappa 75 --tag _k75
  run --dataset "$D" --beta 0.25 --tag _b025; run --dataset "$D" --beta 0.75 --tag _b075
  run --dataset "$D" --k 32 --tag _K32; run --dataset "$D" --k 96 --tag _K96
done
echo done
