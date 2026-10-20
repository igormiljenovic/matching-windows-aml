#!/usr/bin/env bash
# Download only the small IBM AMLworld splits (~1.2 GB) and Elliptic (~0.15 GB zip).
# Large (17 GB/file) and Elliptic2 (26 GB) are deliberately excluded: C: has limited space.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KAGGLE="${HOME}/venvs/nna/bin/kaggle"
IBM=ealtman2019/ibm-transactions-for-anti-money-laundering-aml
mkdir -p "$ROOT/data/raw/ibm" "$ROOT/data/raw/elliptic"
for split in ${SPLITS:-HI-Small LI-Small}; do
  for kind in Trans.csv Patterns.txt accounts.csv; do
    f="${split}_${kind}"
    if [ -s "$ROOT/data/raw/ibm/$f" ] && [ ! -e "$ROOT/data/raw/ibm/$f.kaggle-partial" ]; then echo "skip $f"; continue; fi
    # guard against silent network stalls: 30 min limit per attempt, 3 attempts (kaggle resumes partials)
    for attempt in 1 2 3; do
      timeout 1800 "$KAGGLE" datasets download "$IBM" -f "$f" -p "$ROOT/data/raw/ibm" -q && break
      echo "retry $f ($attempt)"
    done
    if [ ! -s "$ROOT/data/raw/ibm/$f" ] || [ -e "$ROOT/data/raw/ibm/$f.kaggle-partial" ]; then echo "FAILED $f"; exit 1; fi
    # Kaggle may deliver single files zipped
    if [ -f "$ROOT/data/raw/ibm/$f.zip" ]; then
      (cd "$ROOT/data/raw/ibm" && python3 -m zipfile -e "$f.zip" . && rm "$f.zip")
    fi
    echo "got $f"
  done
done
if [ -f "$ROOT/data/raw/elliptic/elliptic-data-set.zip" ] && [ ! -d "$ROOT/data/raw/elliptic/elliptic_bitcoin_dataset" ]; then
  (cd "$ROOT/data/raw/elliptic" && python3 -m zipfile -e elliptic-data-set.zip . && rm elliptic-data-set.zip)
fi
du -sh "$ROOT/data/raw"/*
