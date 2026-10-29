#!/usr/bin/env bash
# IBM Large splits for v3: download -> streaming conversion (no global sort) -> 16-day segments -> delete the CSV.
# One split at a time (each CSV is about 16 GB); a split is skipped if its segments already exist.
# Needs MIN_DISK_GB free on the Windows drive that holds the project before each download.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
MIN_DISK_GB=${MIN_DISK_GB:-35}
for S in ${*:-HI-Large LI-Large}; do
  if [ -f "data/processed/ibm_${S}_segments.json" ]; then echo "skip $S (segments exist)"; continue; fi
  free_gb=$(df -BG --output=avail "$ROOT" | tail -1 | tr -dc '0-9')
  if [ "$free_gb" -lt "$MIN_DISK_GB" ]; then echo "only ${free_gb} GB free, need ${MIN_DISK_GB}: stop"; exit 1; fi
  if [ ! -f "data/processed/ibm_${S}.unsorted.parquet" ]; then
    SPLITS="$S" bash scripts/download_data.sh
    bash scripts/run.sh -c "from pathlib import Path; from nna.data import ibm; r=Path('data/raw/ibm'); \
ibm.prepare_ibm_schema_lazy(r/'${S}_Trans.csv', Path('data/processed'), 'ibm_${S}', patterns_path=r/'${S}_Patterns.txt', sort_output=False)"
    rm -f "data/raw/ibm/${S}_Trans.csv" "data/raw/ibm/${S}_accounts.csv"
  fi
  bash scripts/run.sh scripts/v3/segment_large.py "$S"
  df -h "$ROOT" | tail -1
done
