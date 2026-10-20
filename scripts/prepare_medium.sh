#!/usr/bin/env bash
# IBM Medium splits: download -> convert to Parquet -> delete the 3 GB CSV (disk budget), one at a time.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
for S in HI-Medium LI-Medium; do
  if [ -f "data/processed/ibm_${S}.parquet" ]; then echo "skip $S"; continue; fi
  SPLITS="$S" bash scripts/download_data.sh
  bash scripts/run.sh scripts/prepare_data.py --splits "$S" | head -4
  rm -f "data/raw/ibm/${S}_Trans.csv" "data/raw/ibm/${S}_accounts.csv"
  df -h /mnt/c | tail -1
done
