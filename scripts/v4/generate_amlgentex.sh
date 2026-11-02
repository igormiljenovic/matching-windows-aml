#!/usr/bin/env bash
# AMLGentex data for v4 (docs/PLAN_v4.md), from the template experiment, with the generator in ~/ext/AMLGentex.
# Usage: bash scripts/v4/generate_amlgentex.sh NAME SEED SCALE [key=value ...]
#   SCALE multiplies accounts, normal models and alert patterns (10 is the configuration of the v3 evaluation);
#   key=value overrides a key of the "default" section of data.yaml, e.g. burstiness_bias_alert=0.
# Output: data/raw/amlgentex/NAME/. The processed table is made separately (nna.data.adapters.amlgentex).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
GEN=~/ext/AMLGentex
PY=~/venvs/amlgentex/bin/python
NAME=$1; SEED=$2; SCALE=$3; shift 3
if [ -f "$ROOT/data/raw/amlgentex/$NAME/tx_log.parquet" ]; then echo "skip $NAME"; exit 0; fi
EXP="$GEN/experiments/nna_v4_${NAME}"
rm -rf "$EXP"; cp -r "$GEN/experiments/template_experiment" "$EXP"
C="$EXP/config"
sed -i "s/simulation_name: template_experiment/simulation_name: nna_v4_${NAME}/; s/random_seed: 0/random_seed: ${SEED}/" "$C/data.yaml"
for kv in "$@"; do
  k=${kv%%=*}; v=${kv#*=}
  grep -qE "^\s+$k:" "$C/data.yaml" || { echo "unknown key $k"; exit 1; }
  sed -i -E "s/^(\s+$k:).*/\1 $v/" "$C/data.yaml"
done
for f in accounts normalModels alertPatterns; do
  awk -F, -v s="$SCALE" 'NR==1{print; next}{OFS=","; $1=$1*s; print}' "$C/$f.csv" > "$C/$f.tmp" && mv "$C/$f.tmp" "$C/$f.csv"
done
echo "[$(date '+%F %H:%M')] generating $NAME seed $SEED scale $SCALE overrides: $*"
(cd "$GEN" && "$PY" scripts/generate.py --conf_file "$C/data.yaml")
mkdir -p "$ROOT/data/raw/amlgentex/$NAME"
cp "$EXP/temporal/tx_log.parquet" "$EXP/spatial/alert_models.csv" "$ROOT/data/raw/amlgentex/$NAME/"
echo "[$(date '+%F %H:%M')] generated $NAME"
