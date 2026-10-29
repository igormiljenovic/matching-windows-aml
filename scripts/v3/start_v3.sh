#!/usr/bin/env bash
# Whole v3 evaluation in one go (resumable): data preparation, then run_all_v3.sh.
#   1. IBM HI-Large and LI-Large: download, convert, 16-day segments  (scripts/v3/prepare_large.sh)
#   2. AMLGentex 100k-s0 and 100k-s1                                   (scripts/v3/generate_amlgentex.sh)
#   3. v3 on the new datasets, then on the 11 datasets of the paper   (scripts/v3/run_all_v3.sh)
# Usage (from Windows): wsl -d Debian -- bash scripts/v3/start_v3.sh  > results/v3/start.log 2>&1
set -uo pipefail
cd "$(dirname "$0")/../.."
mkdir -p results/v3/logs
echo "[$(date '+%F %H:%M')] v3 start at $(git rev-parse --short HEAD) ($(git describe --tags --always))"
bash scripts/v3/prepare_large.sh || echo "WARNING: Large preparation incomplete; continuing with the prepared data"
bash scripts/v3/generate_amlgentex.sh || echo "WARNING: AMLGentex generation incomplete; continuing"
bash scripts/v3/run_all_v3.sh
echo "[$(date '+%F %H:%M')] v3 finished"
