#!/usr/bin/env bash
# Additions after reading round 1 (docs/PLAN_v4.md, E3 and E6). Usage: bash ~/nna_v4/repo/scripts/v4/server/lane3.sh
#   paired         scores of the whole Large split on exactly the test rows of s5 and s6
#   eth_structure  who the rows that touch the labelled addresses are (counts only, no detector)
#   eth_scan       activity of the labelled addresses on every 7th day from 2017-07 to 2020 (counts only, files are not kept)
#   e3_report      again, once the sped-up HI-Large has finished
# Finished steps are skipped, so the lane can simply be restarted.
set -uo pipefail
N="$HOME/nna_v4"
export HOME="$N/home" UV_CACHE_DIR="$N/uv-cache"
cd "$N/repo"; L=results/v4/logs; mkdir -p "$L"
run() {  # run <name> <done-file> <command...>
  local name=$1 done=$2; shift 2
  if [ -e "$done" ]; then echo "  skip $name"; return 0; fi
  echo "[$(date '+%F %H:%M')] $name"
  ( while sleep 15; do free -m | awk '/Mem:/{print $3}'; done ) > "$L/$name.mem" & local mon=$!
  "$@" > "$L/$name.log" 2>&1; local rc=$?
  kill $mon 2>/dev/null
  echo "[$(date '+%F %H:%M')] $name exit $rc, peak used on the machine $(sort -n "$L/$name.mem" | tail -1) MB"
  [ $rc -eq 0 ] || echo "FAILED $name (see $L/$name.log)"
  return $rc
}
echo "[$(date '+%F %H:%M')] lane3 at $(git log --oneline -1 | cut -c1-7)"
run paired results/v4/e3/paired.json bash scripts/run.sh scripts/v4/e3_paired.py
run eth_structure results/v4/e6/eth_structure.json bash scripts/run.sh scripts/v4/e6_eth_structure.py "$N/stage/cryptopia_label.csv" data/raw/eth_stream/tx_*.parquet
run eth_scan results/v4/e6/eth_scan.json bash scripts/run.sh scripts/v4/e6_eth_scan.py "$N/stage/cryptopia_label.csv" 2017-07-01 2021-01-01 7
F=results/exp_ensemble/HI-Large-full-f0p1667_metis64_R20/scores_val.parquet
for i in $(seq 240); do [ -f "$F" ] && break; sleep 120; done  # at most 8 hours
run e3_report_fast results/v4/e3/report_fast.done bash -c "bash scripts/run.sh scripts/v4/e3_report.py > /dev/null && touch results/v4/e3/report_fast.done"
echo "[$(date '+%F %H:%M')] lane3 finished"
