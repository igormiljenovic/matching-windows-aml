#!/usr/bin/env bash
# Daily Ethereum transactions from AWS Public Blockchain (no account needed), for a new real dataset of v4.
# Usage: bash scripts/v4/download_eth.sh 2018-11-04 2019-02-12   (start inclusive, end exclusive; existing days are skipped)
# Output: data/raw/eth_stream/tx_<date>.parquet
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/data/raw/eth_stream"; mkdir -p "$OUT"
BASE="https://aws-public-blockchain.s3.us-east-2.amazonaws.com"
d="$1"
while [ "$d" != "$2" ]; do
  f="$OUT/tx_$d.parquet"
  if [ ! -s "$f" ]; then
    keys=$(curl -fsS "$BASE/?list-type=2&prefix=v1.0/eth/transactions/date=$d/" | tr '<' '\n' | sed -n 's/^Key>//p')
    n=$(echo "$keys" | wc -l)
    [ "$n" -eq 1 ] || { echo "$d: expected one file, found $n"; exit 1; }
    curl -fsS -o "$f.part" "$BASE/$keys" && mv "$f.part" "$f"
  fi
  echo "$d $(stat -c %s "$f")"
  d=$(date -d "$d + 1 day" +%F)
done
