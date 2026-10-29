#!/usr/bin/env bash
# AMLGentex datasets for the v3 evaluation (configuration fixed before any of them was generated):
# the template experiment of AMLGentex (github.com/aidotse/AMLGentex) scaled to 100k accounts, with ten
# times its normal models and its alert patterns (7 typologies x 100 attempts), 100 daily steps, seeds 0 and 1.
# The generator lives in ~/ext/AMLGentex with its own virtualenv ~/venvs/amlgentex (not the project env).
# Output: data/raw/amlgentex/100k-s<seed>/ and the processed dataset AMLGentex-100k-s<seed>.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
GEN=~/ext/AMLGentex
PY=~/venvs/amlgentex/bin/python
for SEED in ${*:-0 1}; do
  NAME="100k-s${SEED}"
  if [ -f "$ROOT/data/processed/amlgentex_${NAME}.parquet" ]; then echo "skip $NAME"; continue; fi
  EXP="$GEN/experiments/nna_v3_${NAME}"
  rm -rf "$EXP"; cp -r "$GEN/experiments/template_experiment" "$EXP"
  C="$EXP/config"
  sed -i "s/simulation_name: template_experiment/simulation_name: nna_v3_${NAME}/; s/random_seed: 0/random_seed: ${SEED}/" "$C/data.yaml"
  awk -F, 'NR==1{print; next}{OFS=","; $1=$1*10; print}' "$C/accounts.csv" > "$C/a.tmp" && mv "$C/a.tmp" "$C/accounts.csv"
  awk -F, 'NR==1{print; next}{OFS=","; $1=$1*10; print}' "$C/normalModels.csv" > "$C/n.tmp" && mv "$C/n.tmp" "$C/normalModels.csv"
  awk -F, 'NR==1{print; next}{OFS=","; $1=$1*10; print}' "$C/alertPatterns.csv" > "$C/p.tmp" && mv "$C/p.tmp" "$C/alertPatterns.csv"
  echo "[$(date +%H:%M)] generating $NAME"; head -3 "$C/accounts.csv" "$C/alertPatterns.csv"
  (cd "$GEN" && "$PY" scripts/generate.py --conf_file "$C/data.yaml")
  mkdir -p "$ROOT/data/raw/amlgentex/$NAME"
  cp "$EXP/temporal/tx_log.parquet" "$EXP/spatial/alert_models.csv" "$ROOT/data/raw/amlgentex/$NAME/"
  (cd "$ROOT" && bash scripts/run.sh -c "from nna.data import adapters; d = adapters.amlgentex('${NAME}'); print('${NAME}', d.shape, float(d['label'].mean()))")
done
