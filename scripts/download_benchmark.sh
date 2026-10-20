#!/usr/bin/env bash
# Download the additional benchmark datasets (~4 GB). IBM Medium is handled separately
# (download -> convert -> delete CSV) because of the disk budget.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RAW="$ROOT/data/raw"
KAGGLE="${HOME}/venvs/nna/bin/kaggle"
mkdir -p "$RAW"/{samld,paysim,eth_phishing,tide,transxion}

kg() {  # slug dir
  if [ -z "$(ls -A "$RAW/$2" 2>/dev/null)" ]; then
    "$KAGGLE" datasets download "$1" -p "$RAW/$2" -q --unzip && echo "got $2"
  else echo "skip $2"; fi
}
kg berkanoztas/synthetic-transaction-monitoring-dataset-aml samld
kg ealaxi/paysim1 paysim
kg xblock/ethereum-phishing-transaction-network eth_phishing

# Tide (Zenodo 18804069): list files via API, download each
if [ -z "$(ls -A "$RAW/tide" 2>/dev/null)" ]; then
  python3 - "$RAW/tide" <<'PY'
import json, sys, urllib.request, os
out = sys.argv[1]
rec = json.load(urllib.request.urlopen("https://zenodo.org/api/records/18804069"))
for f in rec["files"]:
    name, url = f["key"], f["links"]["self"]
    print("tide file", name, f["size"])
    urllib.request.urlretrieve(url, os.path.join(out, name))
PY
fi

# TransXion needs git LFS: fetched from Windows Git Bash (see README)
du -sh "$RAW"/*
