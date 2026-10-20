#!/usr/bin/env bash
# IBM Medium splits: download -> convert to Parquet -> delete the 3 GB CSV (disk budget), one at a time.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
for S in HI-Medium LI-Medium; do
  if [ -f "data/processed/ibm_${S}.parquet" ]; then echo "skip $S"; continue; fi
  SPLITS="$S" bash scripts/download_data.sh
  bash scripts/run.sh -c "from pathlib import Path; from nna.data import ibm; r=Path('data/raw/ibm'); ibm.prepare_ibm_schema_lazy(r/'${S}_Trans.csv', Path('data/processed'), 'ibm_${S}', patterns_path=r/'${S}_Patterns.txt')"
  rm -f "data/raw/ibm/${S}_Trans.csv" "data/raw/ibm/${S}_accounts.csv"
  df -h /mnt/c | tail -1
done
