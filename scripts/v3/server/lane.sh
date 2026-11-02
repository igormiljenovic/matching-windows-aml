#!/usr/bin/env bash
# One lane of the v3 run (frozen scripts, only the order of datasets differs from start_v3.sh).
# Usage: bash ~/nna_v3/stage/lane.sh paper|hi-large|li-large|amlgentex
set -uo pipefail
N="$HOME/nna_v3"
export HOME="$N/home" UV_CACHE_DIR="$N/uv-cache"
cd "$N/repo"; mkdir -p results/v3/logs
large() {  # prepare one IBM Large split, then run v3 on its segments (never on an empty list)
  bash scripts/v3/prepare_large.sh "$1" || return 1
  local segs; segs=$(ls data/processed | sed -n "s/^ibm_\($1\)_s\([0-9]*\)\.parquet$/\1-s\2/p" | sort -V)
  [ -n "$segs" ] || { echo "no segments for $1"; return 1; }
  bash scripts/v3/run_all_v3.sh $segs
}
echo "[$(date '+%F %H:%M')] lane $1 at $(git log --oneline -1 | cut -c1-7) ($(git describe --tags))"
case "$1" in
  paper)     bash scripts/v3/run_all_v3.sh HI-Medium LI-Medium ETH-Phishing HI-Small LI-Small TransXion SAML-D Tide-HI Tide-LI PaySim Elliptic ;;
  hi-large)  large HI-Large ;;
  li-large)  large LI-Large ;;
  amlgentex) bash scripts/v3/generate_amlgentex.sh && bash scripts/v3/run_all_v3.sh AMLGentex-100k-s0 AMLGentex-100k-s1 ;;
esac
rc=$?
echo "[$(date '+%F %H:%M')] lane $1 finished (exit $rc)"
